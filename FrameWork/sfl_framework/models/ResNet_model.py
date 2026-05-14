import time
import torch
import torch.nn as nn
import torch.optim as optim
import torchvision
import torchvision.transforms as transforms
from torchvision.models import resnet18
from torch.utils.data import DataLoader, Subset
from typing import Any, Dict

from sfl_framework.model import FLModel

class StreamingResNetFLModel(FLModel):
    def __init__(self, num_classes: int = 10):
        super().__init__()
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model = resnet18(num_classes=num_classes).to(self.device)
        self.criterion = nn.CrossEntropyLoss()
        self.optimizer = optim.Adam(self.model.parameters(), lr=0.001)

    def _get_streaming_dataloader(self, client_id: str, num_clients: int, round_idx: int, batch_size: int):
        transform = transforms.Compose([
            transforms.RandomCrop(32, padding=4),
            transforms.RandomHorizontalFlip(),
            transforms.ToTensor(),
            transforms.Normalize((0.4914, 0.4822, 0.4465), (0.2023, 0.1994, 0.2010)),
        ])

        dataset = torchvision.datasets.CIFAR10(root='./fl_data', train=True, download=True, transform=transform)

        try:
            c_idx = int(client_id.split('-')[-1]) - 1 
        except ValueError:
            c_idx = 0
            
        total_client_data = len(dataset) // num_clients
        fresh_data_per_round = 500 
        
        client_base_offset = c_idx * total_client_data
        start_idx = client_base_offset + ((round_idx - 1) * fresh_data_per_round) % total_client_data
        end_idx = start_idx + fresh_data_per_round

        if end_idx > client_base_offset + total_client_data:
            end_idx = client_base_offset + total_client_data

        indices = list(range(start_idx, end_idx))
        subset = Subset(dataset, indices)
        
        print(f" [Adat puffer] {client_id} | Round {round_idx} | {len(subset)} db FRISS képen tanítunk (Indexek: {start_idx}-{end_idx})")

        return DataLoader(subset, batch_size=batch_size, shuffle=True, num_workers=2)

    def initialize(self) -> None:
        self.model.train()
        self.weights = self.get_weights()

    def train(self, payload: Dict[str, Any]) -> None:
        epochs = payload.get("epochs", 5)
        batch_size = payload.get("batch_size", 32)
        client_id = payload.get("client_id", "client-1")
        num_clients = payload.get("num_clients", 4)
        round_idx = payload.get("round_idx", 1) 

        print(f"🔄 [{client_id}] FL Tanítási kör {round_idx} indul a frissen gyűjtött adatokon...")
        
        dataloader = self._get_streaming_dataloader(client_id, num_clients, round_idx, batch_size)

        self.model.train()
        start_time = time.time()

        for epoch in range(epochs):
            running_loss = 0.0
            
            for batch_idx, (data, target) in enumerate(dataloader):
                data, target = data.to(self.device), target.to(self.device)

                self.optimizer.zero_grad()
                outputs = self.model(data)
                loss = self.criterion(outputs, target)
                
                loss.backward()
                self.optimizer.step()

                running_loss += loss.item()

            print(f"  -> [{client_id}] Epoch [{epoch+1}/{epochs}] - Átlagos veszteség: {running_loss/len(dataloader):.4f}")

        elapsed_time = time.time() - start_time
        print(f"🍻 Buli vége! Kliens: {client_id} | Eltelt idő: {elapsed_time/60:.2f} perc.")
        self.weights = self.get_weights()

    def evaluate(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        self.model.eval()
        batch_size = payload.get("batch_size", 64)
        transform = transforms.Compose([
            transforms.ToTensor(),
            transforms.Normalize((0.4914, 0.4822, 0.4465), (0.2023, 0.1994, 0.2010)),
        ])
        test_dataset = torchvision.datasets.CIFAR10(root='./fl_data', train=False, download=True, transform=transform)
        test_loader = DataLoader(test_dataset, batch_size=batch_size, shuffle=False)
        
        correct = 0
        total = 0
        running_loss = 0.0

        with torch.no_grad():
            for data, target in test_loader:
                data, target = data.to(self.device), target.to(self.device)
                outputs = self.model(data)
                loss = self.criterion(outputs, target)
                running_loss += loss.item()
                _, predicted = outputs.max(1)
                total += target.size(0)
                correct += predicted.eq(target).sum().item()

        accuracy = correct / total
        avg_loss = running_loss / len(test_loader)
        print(f"📊 Global Kiértékelés: Pontosság: {accuracy*100:.2f}%, Loss: {avg_loss:.4f}")
        return {"loss": avg_loss, "accuracy": accuracy}

    def get_weights(self) -> Dict[str, Any]:
        return {k: v.cpu().numpy() for k, v in self.model.state_dict().items()}

    def set_weights(self, weights: Dict[str, Any]) -> None:
        state_dict = {k: torch.tensor(v) for k, v in weights.items()}
        self.model.load_state_dict(state_dict)
        self.weights = weights