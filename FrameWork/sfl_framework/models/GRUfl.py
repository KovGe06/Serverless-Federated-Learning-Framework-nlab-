import torch
import torch.nn as nn

from sfl_framework.model import FLModel
from sfl_framework.trajectories import OBS_LEN, PRED_LEN

HIDDEN_SIZE = 32
SCALE = 100.0
LEARNING_RATE = 0.001
EPOCHS = 3
BATCH_SIZE = 64


class GRUNet(nn.Module):
    def __init__(self):
        super().__init__()
        self.gru = nn.GRU(input_size=2, hidden_size=HIDDEN_SIZE, batch_first=True)
        self.output_layer = nn.Linear(HIDDEN_SIZE, PRED_LEN * 2)

    def forward(self, x):
        out, _ = self.gru(x)
        last = out[:, -1, :]
        return self.output_layer(last).view(-1, PRED_LEN, 2)


def split_samples(samples):
    data = torch.tensor(samples) / SCALE
    data = data.view(-1, OBS_LEN + PRED_LEN, 2)
    x = data[:, :OBS_LEN]
    y = data[:, OBS_LEN:]
    return x, y


class Model(FLModel):

    def initialize(self):
        torch.manual_seed(42)
        self.net = GRUNet()
        self.n_samples = 0

    def train(self, payload):
        x, y = split_samples(payload["data"])
        optimizer = torch.optim.Adam(self.net.parameters(), lr=LEARNING_RATE)

        for epoch in range(EPOCHS):
            order = torch.randperm(len(x))
            for i in range(0, len(x), BATCH_SIZE):
                batch = order[i:i + BATCH_SIZE]
                optimizer.zero_grad()
                loss = nn.functional.mse_loss(self.net(x[batch]), y[batch])
                loss.backward()
                optimizer.step()

        self.n_samples = len(x)

    def evaluate(self, payload):
        x, y = split_samples(payload["data"])
        with torch.no_grad():
            pred = self.net(x)
            mse = nn.functional.mse_loss(pred, y).item()
            distance = torch.norm(pred - y, dim=2) * SCALE    # hiba pixelben, pontonként
            ade = distance.mean().item()                      # átlagos hiba
            fde = distance[:, -1].mean().item()               # hiba az utolsó pontban
            # torzítás: az utolsó pontban átlagosan merre téved a modell (pixelben)
            bias = (pred[:, -1] - y[:, -1]).mean(dim=0) * SCALE
        return {"mse": mse, "ade": ade, "fde": fde,
                "bias_x": bias[0].item(), "bias_y": bias[1].item()}

    def predict(self, payload):
        x = torch.tensor(payload["observed"], dtype=torch.float32) / SCALE
        x = x.view(-1, OBS_LEN, 2)
        with torch.no_grad():
            pred = self.net(x) * SCALE
        return pred.tolist()

    def get_weights(self):
        weights = {}
        for name, value in self.net.state_dict().items():
            weights[name] = value.tolist()
        weights["_data_count"] = self.n_samples
        return weights

    def set_weights(self, weights):
        state = {}
        for name, value in weights.items():
            if not name.startswith("_"):
                state[name] = torch.tensor(value)
        self.net.load_state_dict(state)
