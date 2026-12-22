import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.nn import CrossEntropyLoss


class RobertaClassificationHead(nn.Module):
    """Head for sentence-level classification tasks (v1 symmetric MLP)."""

    def __init__(self, config):
        super().__init__()
        self.dense = nn.Linear(config.hidden_size * 2, config.hidden_size)
        self.dropout = nn.Dropout(config.hidden_dropout_prob)
        self.out_proj = nn.Linear(config.hidden_size, 2)

    def forward(self, features, **kwargs):
        x = features[:, 0, :]  # take <s> token (equiv. to [CLS])
        pairs = x.reshape(-1, 2, x.size(-1))
        return self.forward_vectors(pairs[:, 0], pairs[:, 1])

    def forward_vectors(self, left, right):
        # Clone scoring must be invariant to which file is uploaded first.
        x = torch.cat((torch.abs(left - right), left * right), dim=-1)
        x = self.dropout(x)
        x = self.dense(x)
        x = torch.tanh(x)
        x = self.dropout(x)
        x = self.out_proj(x)
        return x


class MetricPairClassificationHead(nn.Module):
    """Order-invariant Siamese metric-projection head (v2).

    Centers and L2-normalizes frozen GraphCodeBERT CLS vectors using training-split
    statistics stored as buffers, projects into a learned metric space, and scores
    [|za - zb|, za * zb, cos(za, zb)].
    """

    def __init__(self, config, proj_dim: int = 384, mlp_dim: int = 256, dropout: float = 0.2):
        super().__init__()
        d = config.hidden_size
        self.register_buffer("feature_mean", torch.zeros(1, d))
        self.register_buffer("feature_std", torch.ones(1, d))
        self.proj = nn.Sequential(
            nn.Linear(d, proj_dim),
            nn.LayerNorm(proj_dim),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(proj_dim, proj_dim),
        )
        self.cls = nn.Sequential(
            nn.Linear(proj_dim * 2 + 1, mlp_dim),
            nn.LayerNorm(mlp_dim),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(mlp_dim, 2),
        )

    def set_normalization(self, mean: torch.Tensor, std: torch.Tensor) -> None:
        self.feature_mean.copy_(mean.reshape(1, -1))
        self.feature_std.copy_(std.reshape(1, -1))

    def project(self, vecs: torch.Tensor) -> torch.Tensor:
        centered = (vecs - self.feature_mean) / self.feature_std
        unit = F.normalize(centered, dim=-1, eps=1e-8)
        return F.normalize(self.proj(unit), dim=-1, eps=1e-8)

    def forward(self, features, **kwargs):
        x = features[:, 0, :]
        pairs = x.reshape(-1, 2, x.size(-1))
        return self.forward_vectors(pairs[:, 0], pairs[:, 1])

    def forward_vectors(self, left: torch.Tensor, right: torch.Tensor) -> torch.Tensor:
        za = self.project(left)
        zb = self.project(right)
        cos = (za * zb).sum(dim=-1, keepdim=True)
        feat = torch.cat((torch.abs(za - zb), za * zb, cos), dim=-1)
        return self.cls(feat)


class Model(nn.Module):
    def __init__(self, encoder, config, tokenizer, args):
        super(Model, self).__init__()
        self.encoder = encoder
        self.config = config
        self.tokenizer = tokenizer
        self.classifier = RobertaClassificationHead(config)
        self.args = args

    def forward(self, inputs_ids_1, position_idx_1, attn_mask_1, inputs_ids_2, position_idx_2, attn_mask_2, labels=None):
        bs, l = inputs_ids_1.size()
        inputs_ids = torch.cat((inputs_ids_1.unsqueeze(1), inputs_ids_2.unsqueeze(1)), 1).view(bs * 2, l)
        position_idx = torch.cat((position_idx_1.unsqueeze(1), position_idx_2.unsqueeze(1)), 1).view(bs * 2, l)
        attn_mask = torch.cat((attn_mask_1.unsqueeze(1), attn_mask_2.unsqueeze(1)), 1).view(bs * 2, l, l)

        nodes_mask = position_idx.eq(0)
        token_mask = position_idx.ge(2)
        inputs_embeddings = self.encoder.roberta.embeddings.word_embeddings(inputs_ids)
        nodes_to_token_mask = nodes_mask[:, :, None] & token_mask[:, None, :] & attn_mask
        nodes_to_token_mask = nodes_to_token_mask / (nodes_to_token_mask.sum(-1) + 1e-10)[:, :, None]
        avg_embeddings = torch.einsum("abc,acd->abd", nodes_to_token_mask, inputs_embeddings)
        inputs_embeddings = inputs_embeddings * (~nodes_mask)[:, :, None] + avg_embeddings * nodes_mask[:, :, None]

        outputs = self.encoder.roberta(
            inputs_embeds=inputs_embeddings,
            attention_mask=attn_mask,
            position_ids=position_idx,
            token_type_ids=position_idx.eq(-1).long(),
        )[0]
        logits = self.classifier(outputs)
        prob = F.softmax(logits, dim=-1)
        if labels is not None:
            loss_fct = CrossEntropyLoss()
            loss = loss_fct(logits, labels)
            return loss, prob
        return prob
