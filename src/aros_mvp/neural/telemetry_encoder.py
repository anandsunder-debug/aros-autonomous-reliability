"""Optional graph-conditioned diagonal state-space telemetry encoder.

The graph is an explicit, trusted input snapshot; this module does not infer
operational dependencies. The encoder emits latent representations only and
has no action or actuator interface.
"""
from __future__ import annotations

try:
    import torch
    from torch import nn
except ImportError as exc:  # pragma: no cover - depends on optional extra
    raise ImportError(
        "AROS Neural telemetry encoding requires the optional 'neural' extra: "
        "pip install 'aros-autonomous-mvp[neural]'"
    ) from exc


class DiagonalStateSpace(nn.Module):
    """Stable diagonal recurrent state update with learnable decay factors."""

    def __init__(self, input_dim: int, hidden_dim: int):
        super().__init__()
        if input_dim < 1 or hidden_dim < 1:
            raise ValueError("input_dim and hidden_dim must be positive")
        self.input_projection = nn.Linear(input_dim, hidden_dim)
        self.logit_decay = nn.Parameter(torch.zeros(hidden_dim))

    def forward(self, sequence: torch.Tensor) -> torch.Tensor:
        # sequence: [batch, time, nodes, input_dim]
        if sequence.ndim != 4:
            raise ValueError("sequence must have shape [batch, time, nodes, features]")
        drive = torch.tanh(self.input_projection(sequence))
        decay = torch.sigmoid(self.logit_decay).view(1, 1, -1)
        state = torch.zeros_like(drive[:, 0])
        outputs = []
        for step in range(drive.shape[1]):
            state = decay * state + (1.0 - decay) * drive[:, step]
            outputs.append(state)
        return torch.stack(outputs, dim=1)


class NeuralTelemetryEncoder(nn.Module):
    """Encode [B,T,N,F] telemetry using explicit graph context and an SSM.

    Adjacency convention: A[source, target] = 1 means source sends influence
    to target. Incoming neighbour features are aggregated at each target node.
    Missing values are zeroed and accompanied by an explicit observation mask.
    """

    def __init__(self, feature_dim: int = 6, hidden_dim: int = 96,
                 output_dim: int = 32):
        super().__init__()
        if feature_dim < 1 or hidden_dim < 1 or output_dim < 1:
            raise ValueError("all dimensions must be positive")
        self.feature_dim = feature_dim
        self.input_projection = nn.Linear(feature_dim * 3, hidden_dim)
        self.temporal = DiagonalStateSpace(hidden_dim, hidden_dim)
        self.output_projection = nn.Sequential(
            nn.LayerNorm(hidden_dim), nn.Linear(hidden_dim, output_dim)
        )

    def forward(self, telemetry: torch.Tensor, adjacency: torch.Tensor,
                observed_mask: torch.Tensor | None = None) -> torch.Tensor:
        if telemetry.ndim != 4:
            raise ValueError("telemetry must have shape [batch, time, nodes, features]")
        batch, steps, nodes, features = telemetry.shape
        if steps < 1 or nodes < 1 or features != self.feature_dim:
            raise ValueError("telemetry dimensions do not match encoder configuration")
        if adjacency.ndim == 2:
            adjacency = adjacency.unsqueeze(0).expand(batch, -1, -1)
        if adjacency.shape != (batch, nodes, nodes):
            raise ValueError("adjacency must have shape [nodes,nodes] or [batch,nodes,nodes]")
        if torch.any(adjacency < 0) or not torch.isfinite(adjacency).all():
            raise ValueError("adjacency must be finite and non-negative")
        # Accept integer adjacency matrices and align all inputs to telemetry's
        # device/dtype before graph aggregation.
        adjacency = adjacency.to(device=telemetry.device, dtype=telemetry.dtype)

        if observed_mask is None:
            observed_mask = torch.ones_like(telemetry, dtype=torch.bool)
        elif observed_mask.shape != telemetry.shape:
            raise ValueError("observed_mask must have the same shape as telemetry")
        mask_bool = observed_mask.to(device=telemetry.device, dtype=torch.bool)
        mask = mask_bool.to(dtype=telemetry.dtype)
        visible = torch.where(mask_bool, telemetry, torch.zeros_like(telemetry))
        if not torch.isfinite(visible).all():
            raise ValueError("observed telemetry values must be finite")

        # A[source,target] aggregates source features into each target node.
        incoming = torch.einsum("bij,btif->btjf", adjacency, visible)
        degree = adjacency.sum(dim=1).clamp_min(1.0).view(batch, 1, nodes, 1)
        neighbour_mean = incoming / degree
        encoded_input = torch.cat([visible, mask, neighbour_mean], dim=-1)
        projected = torch.tanh(self.input_projection(encoded_input))
        latent = self.temporal(projected)
        return self.output_projection(latent)
