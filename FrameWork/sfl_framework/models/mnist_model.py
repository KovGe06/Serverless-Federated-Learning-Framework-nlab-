"""Simple MNIST digit classification model plugin.

A basic 2-layer dense neural network for MNIST digit classification.
Uses softmax for output and cross-entropy loss.

Expected payload format::

    {"data": [[features], label], ...} where features is flattened 28x28 image (784 floats), label is int 0-9

Weights::

    {"W1": [[...]], "b1": [...], "W2": [[...]], "b2": [...]}
"""

import numpy as np
from typing import Any, Dict, List

from sfl_framework.model import FLModel

class Model(FLModel):
    """3-layer dense NN for MNIST classification.
    Layer 1: 784 -> 512, ReLU
    Layer 2: 512 -> 256, ReLU  
    Layer 3: 256 -> 10, Softmax
    """

    INPUT_SIZE = 784
    HIDDEN_SIZE_1 = 512
    HIDDEN_SIZE_2 = 256
    OUTPUT_SIZE = 10
    LEARNING_RATE = 0.01

    def initialize(self) -> None:
        self.weights = {
            "W1": np.random.randn(self.INPUT_SIZE, self.HIDDEN_SIZE_1) * np.sqrt(2.0 / self.INPUT_SIZE),
            "b1": np.zeros(self.HIDDEN_SIZE_1),
            "W2": np.random.randn(self.HIDDEN_SIZE_1, self.HIDDEN_SIZE_2) * np.sqrt(2.0 / self.HIDDEN_SIZE_1),
            "b2": np.zeros(self.HIDDEN_SIZE_2),
            "W3": np.random.randn(self.HIDDEN_SIZE_2, self.OUTPUT_SIZE) * np.sqrt(2.0 / self.HIDDEN_SIZE_2),
            "b3": np.zeros(self.OUTPUT_SIZE),
        }

    def _forward(self, X: np.ndarray):
        z1 = X @ self.weights["W1"] + self.weights["b1"]
        a1 = self._relu(z1)
        z2 = a1 @ self.weights["W2"] + self.weights["b2"]
        a2 = self._relu(z2)
        z3 = a2 @ self.weights["W3"] + self.weights["b3"]
        a3 = self._softmax(z3)
        return z1, a1, z2, a2, a3

    def _backward(self, X, y, z1, a1, z2, a2, a3) -> None:
        batch_size = X.shape[0]

        dz3 = a3 - y
        dW3 = a2.T @ dz3 / batch_size
        db3 = np.sum(dz3, axis=0) / batch_size

        da2 = dz3 @ self.weights["W3"].T
        dz2 = da2 * self._relu_deriv(z2)
        dW2 = a1.T @ dz2 / batch_size
        db2 = np.sum(dz2, axis=0) / batch_size

        da1 = dz2 @ self.weights["W2"].T
        dz1 = da1 * self._relu_deriv(z1)
        dW1 = X.T @ dz1 / batch_size
        db1 = np.sum(dz1, axis=0) / batch_size

        self.weights["W3"] -= self.LEARNING_RATE * dW3
        self.weights["b3"] -= self.LEARNING_RATE * db3
        self.weights["W2"] -= self.LEARNING_RATE * dW2
        self.weights["b2"] -= self.LEARNING_RATE * db2
        self.weights["W1"] -= self.LEARNING_RATE * dW1
        self.weights["b1"] -= self.LEARNING_RATE * db1

    def train(self, payload: Dict[str, Any]) -> None:
        samples = payload.get("data", [])
        if not samples:
            return
        X_list, y_list = [], []
        for sample in samples:
            if len(sample) == 2:
                features, label = sample
                if len(features) == self.INPUT_SIZE and isinstance(label, int) and 0 <= label < self.OUTPUT_SIZE:
                    X_list.append(features)
                    y_onehot = np.zeros(self.OUTPUT_SIZE)
                    y_onehot[label] = 1.0
                    y_list.append(y_onehot)
        if not X_list:
            return
        X = np.array(X_list)
        y = np.array(y_list)
        z1, a1, z2, a2, a3 = self._forward(X)
        self._backward(X, y, z1, a1, z2, a2, a3)

    def evaluate(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        samples = payload.get("data", [])
        if not samples:
            return {"accuracy": 0.0, "loss": float('inf')}
        X_list, y_true = [], []
        for sample in samples:
            if len(sample) == 2:
                features, label = sample
                if len(features) == self.INPUT_SIZE and isinstance(label, int) and 0 <= label < self.OUTPUT_SIZE:
                    X_list.append(features)
                    y_true.append(label)
        if not X_list:
            return {"accuracy": 0.0, "loss": float('inf')}
        X = np.array(X_list)
        y_true = np.array(y_true)
        _, _, _, _, a3 = self._forward(X)
        y_pred = np.argmax(a3, axis=1)
        accuracy = np.mean(y_pred == y_true)
        y_onehot = np.zeros((len(y_true), self.OUTPUT_SIZE))
        y_onehot[np.arange(len(y_true)), y_true] = 1.0
        loss = -np.mean(np.sum(y_onehot * np.log(a3 + 1e-8), axis=1))
        return {"accuracy": float(accuracy), "loss": float(loss)}
    
    def _relu(self, x: np.ndarray) -> np.ndarray:
        return np.maximum(0, x)

    def _relu_deriv(self, x: np.ndarray) -> np.ndarray:
        return (x > 0).astype(float)

    def _softmax(self, x: np.ndarray) -> np.ndarray:
        exp_x = np.exp(x - np.max(x, axis=1, keepdims=True))
        return exp_x / np.sum(exp_x, axis=1, keepdims=True)