# Published evaluation reports

Place a metrics-only `model.json` artifact from a labelled held-out **Java or
Python** evaluation here to show it on the CloneScope **Measured Evaluations**
page after deployment. C-only artifacts are intentionally excluded from this UI.

Use the helper from `backend/`:

```powershell
.\.venv311\Scripts\python.exe .\publish_evaluation_report.py `
  --artifact .\training_runs\java-pilot\model.json `
  --name java-pilot.json
```

Do not place model weights, feature arrays, datasets, source code, API keys, or
user uploads in this folder. The report must retain its dataset scope and held-out
validation/test counts. The UI calculates macro and pooled summaries from all
valid reports, rather than using hard-coded benchmark values.
