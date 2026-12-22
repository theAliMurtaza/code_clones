---
title: CloneScope Model
emoji: 🔎
colorFrom: blue
colorTo: purple
sdk: gradio
sdk_version: 6.9.0
python_version: "3.10"
app_file: app.py
pinned: false
models:
  - microsoft/graphcodebert-base
---

# CloneScope model service

Select **ZeroGPU** hardware in Space Settings and set `SEMANTIC_API_KEY` as a
Secret before starting the app. Gradio API names: `/info`, `/embed`, `/predict`,
`/score_pairs`. Requests require the `X-Semantic-Api-Key` header. Render uses a
Hugging Face token separately for Space access and ZeroGPU quota attribution.

Includes the validated `graphcodebert-metric-head-v2` pairwise classifier head
for Java (`java:java`) alongside base GraphCodeBERT embeddings for Python. No
database or frontend configuration belongs in this model-only Space.
