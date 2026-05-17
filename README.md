# Serverless Federated Learning Framework

Event-driven, hierarchical federated learning on Kubernetes + Knative.  
Clients train locally, local aggregators collect weights, a global aggregator broadcasts the updated model back.

---

## Architecture

```
Edge clients (sfl-edge cluster)
  gateway → preprocessor → training → [weights]
                                          ↓
Local aggregators (sfl-local cluster)
  receiver → counter → aggregator → [local avg]
                                          ↓
Global aggregator (sfl-global cluster)
  receiver → counter → aggregator → updater → clients
```

State is kept in **Valkey** (Redis-compatible).  
Components communicate via **Knative Eventing** (CloudEvents structured mode).

---

## Quick Start

### 1. Install the framework package

```bash
cd FrameWork
pip install -e .
```

### 2. Deploy to clusters

```bash
# Client side
kubectl --context kind-sfl-edge apply -f Client/manifest.yaml

# Local aggregator
kubectl --context kind-sfl-local apply -f Aggregator/local_manifest.yaml

# Global aggregator
kubectl --context kind-sfl-global apply -f Aggregator/global_manifest.yaml
```

### 3. Run the test

```bash
python Tests/sfl_test.py                                        # default: linear_regression / fed_avg
python Tests/sfl_test.py --model neural_trajectory --rounds 10
python Tests/sfl_test.py --model linear_regression --aggregator fed_median --rounds 5 --clients 1
```

What the test shows:
- E2E round latency (data submitted → global model received)
- Training loss (MSE / RMSE) per round
- Client divergence (std of per-client losses)
- Loss improvement % across rounds
- Optional matplotlib plot saved next to the script

---

## Changing the Model or Aggregator

The model and aggregator running in the cluster are set via environment variables on the Knative services.  
The test scripts accept `--model` and `--aggregator` and pass them to the cluster at startup (see `long_running_test.py` for the `configure_services()` helper that patches the env vars live).

For quick one-off changes without redeploying:

```bash
kubectl --context kind-sfl-edge patch ksvc training-client-1 \
  --type=json -p='[{"op":"replace","path":"/spec/template/spec/containers/0/env/0/value","value":"neural_trajectory"}]'
```

Or use the `--model` / `--aggregator` flags in `long_running_test.py`, which patches all services automatically.

### Available models

| Name | Description | Input format |
|------|-------------|--------------|
| `linear_regression` | y = slope·x + bias | `[[x, y], ...]` |
| `neural_trajectory` | 2-layer dense NN, 2D trajectory prediction | `[[x1,y1,...,x10,y10, xT,yT], ...]` |
| `mnist_model` | 3-layer dense NN for digit classification | `[[784 floats, label], ...]` |
| `pytorch_trajectory` | LSTM trajectory predictor | see pytorch_trajectory.py |
| `ResNet_model` | ResNet-18 for CIFAR-10 | streaming, no payload needed |

### Available aggregators

| Name | Description |
|------|-------------|
| `fed_avg` | Federated Averaging – uniform mean |
| `fed_median` | Coordinate-wise median – Byzantine-robust |
| `fed_weighted_avg` | Weighted by `_data_count` – proportional to local dataset size |

---

## Writing a Custom Model

Create `FrameWork/sfl_framework/models/my_model.py`:

```python
from typing import Any, Dict
from sfl_framework.model import FLModel

class Model(FLModel):                  # class must be named "Model"

    def initialize(self) -> None:
        self.weights = {"w": 0.0}      # any JSON-serialisable dict

    def train(self, payload: Dict[str, Any]) -> None:
        data = payload.get("data", []) # list of samples from the gateway
        # ... update self.weights in-place ...

    def evaluate(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        data = payload.get("data", [])
        # ... compute metrics ...
        return {"mse": 0.0, "rmse": 0.0, "param_count": 1}
        # keys "mse"/"rmse" and/or "accuracy"/"loss" are shown in the test output
```

Then set `MODEL_NAME=my_model` on the training Knative service.  
No other changes needed.

---

## Writing a Custom Aggregator

Create `FrameWork/sfl_framework/aggregators/my_agg.py`:

```python
from typing import Any, Dict, List
from sfl_framework.aggregator import FLAggregator

class Aggregator(FLAggregator):        # class must be named "Aggregator"

    def aggregate(self, weights_list: List[Dict[str, Any]]) -> Dict[str, Any]:
        # keys starting with "_" are metadata, skip them
        result = {}
        for key in weights_list[0]:
            if key.startswith("_"):
                continue
            vals = [w[key] for w in weights_list]
            result[key] = sum(vals) / len(vals)   # simple average
        return result
```

Then set `AGGREGATOR_NAME=my_agg` on both aggregator Knative services.

---

## Key Concepts

### Keys in Valkey

```
{client_id}:data:processed          preprocessed training data (set by preprocessor)
{client_id}:model:weights           local trained weights (set by training)
{client_id}:model:global_weights    latest global model (set by client updater)
{client_id}:model:global_version    version counter (incremented on each global update)
{client_id}:metrics                 list of per-round JSON metric records

{local_id}:pending_weights          hash: sender_id → weights (collected by receiver)
{local_id}:aggregated:weights       aggregation result (read by aggregator updater)
{local_id}:aggregation_in_progress  distributed lock (setnx)
```

### CloudEvents

All inter-service communication uses CloudEvents structured mode.  
One function: `sfl_framework.events.send_event(event_type, source, data, **extensions)`.

| Event type | Sender | Receiver |
|------------|--------|----------|
| `sfl.data.arrived` | gateway | preprocessor |
| `data.preprocessed` | preprocessor | training |
| `sfl.client.weights.ready` | training | local aggregator receiver |
| `sfl.weights.received` | receiver | counter |
| `sfl.aggregation.start` | counter | aggregator |
| `sfl.local.weights.aggregated` | local aggregator | global aggregator receiver |
| `sfl.model.updated` | global aggregator | client updater |

### Metrics stored per round

Each training round appends a JSON record to `{client_id}:metrics`:

```json
{
  "round": 3,
  "loss_mse": 0.012345,
  "loss_rmse": 0.111111,
  "accuracy": 0.0,
  "n_samples": 200,
  "train_ms": 42.1,
  "param_count": 2,
  "model": "linear_regression",
  "timestamp": 1716000000.123
}
```

Retrieve via `GET /metrics/{client_id}` on the gateway service.

---

## Test Scripts

| Script | Purpose |
|--------|---------|
| `Tests/sfl_test.py` | **Main test** – E2E, loss, latency, divergence. Parametrised by model/aggregator/rounds. |
| `Tests/long_running_test.py` | Multi-round convergence with live kubectl patching of model/aggregator. |
| `Tests/performance_test.py` | Detailed phase-level latency breakdown (preprocessing / training / aggregation). |
| `Tests/integration_test.py` | Minimal smoke test – checks that the global model arrives. |

```bash
# Quick sanity check (5 rounds, default model+aggregator)
python Tests/sfl_test.py

# Convergence study: 30 rounds, trajectory model, weighted avg
python Tests/long_running_test.py --model neural_trajectory --aggregator fed_weighted_avg --rounds 30

# Latency analysis
python Tests/performance_test.py --rounds 5 --clients 4
```

---

## Project Structure

```
FrameWork/sfl_framework/
  model.py             FLModel abstract base class
  aggregator.py        FLAggregator abstract base class
  registry.py          Dynamic model/aggregator loader
  model_wrapper.py     Wraps FLModel for use in training service
  aggregator_wrapper.py
  valkey_client.py     All Valkey operations (single module)
  events.py            send_event() – all Knative event sending
  models/
    linear_regression.py
    neural_trajectory.py
    mnist_model.py
    pytorch_trajectory.py
    ResNet_model.py
  aggregators/
    fed_avg.py
    fed_median.py
    fed_weighted_avg.py

Client/
  Ingress_Gateway/gateway.py      HTTP entry point → Knative broker
  Preprocessing/preprocessor.py   Normalises data → Valkey + event
  Training/training.py            Trains model → Valkey + sends weights
  Updater/updater.py              Receives global model → Valkey

Aggregator/
  Reciever/receiver.py    Collects client weights → Valkey hash
  Counter/counter.py      Threshold / timeout trigger
  Aggregator/aggregator.py  Runs aggregation → sends result event
  Updater/updater.py      Reads aggregated weights → HTTP push to clients

Tests/
  sfl_test.py                 Main cluster test
  long_running_test.py        Convergence study
  performance_test.py         Latency analysis
  integration_test.py         Smoke test
  generators/                 Synthetic data generators
```
