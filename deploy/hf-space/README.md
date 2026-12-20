---
title: SupervisorMatch API
emoji: 🎓
colorFrom: green
colorTo: yellow
sdk: docker
app_port: 7860
pinned: false
---

# SupervisorMatch API

FastAPI backend for SupervisorMatch: supervisor ranking (MiniLM + FAISS HNSW), researcher and institution
profiles, academic-mobility and analysis endpoints, served from a precomputed Parquet snapshot built with
Apache Spark and Delta Lake from the OpenAlex scholarly graph (CC0).

Health check: `/api/health` · Stats: `/api/stats`
