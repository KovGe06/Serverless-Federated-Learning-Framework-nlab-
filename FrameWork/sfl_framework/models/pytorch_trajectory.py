"""PyTorch LSTM for image-feature-based trajectory prediction.

Simulates a real-world pipeline where an on-device CNN extracts compact
feature vectors from consecutive video frames, and a recurrent model
predicts the next position of the moving object.

Architecture::

    FrameFeatures (8-D per step, 5 steps)
        → LSTM (hidden=32, 2 layers)
        → Linear(32 → 2)

Parameter count::

    LSTM layer-1 : 4×(8+32)×32  + 4×32 =  5248
    LSTM layer-2 : 4×(32+32)×32 + 4×32 =  8320
    Linear       : 32×2 + 2           =    66
    ──────────────────────────────────────────
    Total: ~13 634 parameters

Data format::

    {"data": [[f1_1,...,f5_8, xT, yT], ...]}

    Each sample: SEQ_LEN×FEATURE_DIM + 2 = 5×8 + 2 = 42 floats
      - first 40 values: 5 consecutive frame features (flattened)
      - last 2 values  : next position target (x, y)

Requires the sfl-client-training-torch Docker image (includes PyTorch).
Falls back to a deterministic dummy if torch is unavailable so that the
framework can still import the module (e.g. during unit tests).
"""
from typing import Any, Dict, List

import numpy as np

try:
    import torch
    import torch.nn as nn
    _TORCH = True
except ImportError:
    _TORCH = False

from sfl_framework.model import FLModel

SEQ_LEN     = 5
FEATURE_DIM = 8
HIDDEN_DIM  = 32
N_LAYERS    = 2
OUTPUT_DIM  = 2
SAMPLE_SIZE = SEQ_LEN * FEATURE_DIM + OUTPUT_DIM   # 42


if _TORCH:
    class _LSTMNet(nn.Module):
        def __init__(self):
            super().__init__()
            self.lstm = nn.LSTM(
                input_size=FEATURE_DIM,
                hidden_size=HIDDEN_DIM,
                num_layers=N_LAYERS,
                batch_first=True,
            )
            self.head = nn.Linear(HIDDEN_DIM, OUTPUT_DIM)

        def forward(self, x: "torch.Tensor") -> "torch.Tensor":
            # x: (batch, SEQ_LEN, FEATURE_DIM)
            out, _ = self.lstm(x)
            return self.head(out[:, -1])          # last timestep → (batch, 2)
else:
    _LSTMNet = None



class Model(FLModel):
    LR     = 0.001
    EPOCHS = 5


    def _build_net(self):
        if not _TORCH:
            raise ImportError(
                "PyTorch is not installed.  "
                "Build and deploy the sfl-client-training-torch image."
            )
        net = _LSTMNet()
        return net

    def _net_to_weights(self, net) -> Dict[str, Any]:
        """Serialize PyTorch state dict to JSON-safe lists."""
        w: Dict[str, Any] = {}
        for name, param in net.named_parameters():
            w[name] = param.detach().cpu().numpy().tolist()
        w["_data_count"] = int(self.weights.get("_data_count", 0))
        return w

    def _weights_to_net(self, net) -> None:
        """Load serialized weights into the network."""
        sd = {}
        for name, param in net.named_parameters():
            if name in self.weights:
                arr = np.array(self.weights[name], dtype=np.float32)
                sd[name] = torch.from_numpy(arr)
        net.load_state_dict(sd, strict=False)

    def _parse_samples(self, raw: list):
        """Return (X_tensor, Y_tensor) from raw sample list, or None."""
        valid = [
            s for s in raw
            if isinstance(s, (list, tuple)) and len(s) >= SAMPLE_SIZE
        ]
        if not valid:
            return None, None
        data = np.array(valid, dtype=np.float32)
        n_feat = SEQ_LEN * FEATURE_DIM
        # Reshape input: (batch, SEQ_LEN, FEATURE_DIM)
        X_np = data[:, :n_feat].reshape(-1, SEQ_LEN, FEATURE_DIM)
        Y_np = data[:, n_feat : n_feat + OUTPUT_DIM]
        return torch.from_numpy(X_np), torch.from_numpy(Y_np)


    def initialize(self) -> None:
        net = self._build_net()
        self.weights = self._net_to_weights(net)
        self.weights["_data_count"] = 0

    def train(self, payload: Dict[str, Any]) -> None:
        raw = payload.get("data", [])
        X, Y = self._parse_samples(raw)
        if X is None:
            return

        net = self._build_net()
        self._weights_to_net(net)
        net.train()

        opt = torch.optim.Adam(net.parameters(), lr=self.LR)
        loss_fn = nn.MSELoss()

        for _ in range(self.EPOCHS):
            opt.zero_grad()
            pred = net(X)
            loss = loss_fn(pred, Y)
            loss.backward()
            opt.step()

        new_w = self._net_to_weights(net)
        new_w["_data_count"] = int(self.weights.get("_data_count", 0)) + len(X)
        self.weights = new_w

    def evaluate(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        raw = payload.get("data", [])
        X, Y = self._parse_samples(raw)
        if X is None:
            return {"mse": 0.0, "param_count": self._count_params()}

        net = self._build_net()
        self._weights_to_net(net)
        net.eval()
        with torch.no_grad():
            pred = net(X)
            mse = float(nn.MSELoss()(pred, Y).item())
        return {
            "mse": round(mse, 6),
            "rmse": round(float(np.sqrt(mse)), 6),
            "param_count": self._count_params(),
        }

    def _count_params(self) -> int:
        total = 0
        for k, v in self.weights.items():
            if k.startswith("_"):
                continue
            total += np.array(v).size
        return total
