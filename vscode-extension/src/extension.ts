import * as vscode from "vscode";
import * as path from "node:path";

const SECRET_KEY = "clonescope.accessToken";
const EXTENSIONS = new Set([".py", ".java", ".c", ".h"]);
const IGNORED_GLOB = "**/{.git,node_modules,dist,build,.venv,venv,__pycache__}/**";

type ClonePair = {
  id?: string;
  file_a: string;
  file_b: string;
  lines_a: [number, number];
  lines_b: [number, number];
  clone_type: string;
  similarity: number;
  token_sim?: number;
  description?: string;
};
type Job = { id?: string; status: "queued" | "running" | "done" | "failed"; error?: string; clone_pairs?: ClonePair[]; };
type RefactorPreview = {
  files: Array<{ filename: string; content: string }>;
  report: { automatic_change_count?: number; review_plans?: unknown[] };
};

class CloneResultItem extends vscode.TreeItem {
  constructor(readonly pair: ClonePair) {
    super(`${pair.clone_type} · ${Math.round(pair.similarity * 100)}%`, vscode.TreeItemCollapsibleState.None);
    this.description = `${pair.file_a}:${pair.lines_a[0]} ↔ ${pair.file_b}:${pair.lines_b[0]}`;
    this.tooltip = pair.description ?? this.description;
    this.command = { command: "clonescope.openPair", title: "Open clone", arguments: [pair] };
    this.iconPath = new vscode.ThemeIcon("references");
  }
}

class ResultsProvider implements vscode.TreeDataProvider<CloneResultItem> {
  private readonly emitter = new vscode.EventEmitter<CloneResultItem | undefined>();
  readonly onDidChangeTreeData = this.emitter.event;
  private pairs: ClonePair[] = [];
  setResults(pairs: ClonePair[]): void { this.pairs = pairs; this.emitter.fire(undefined); }
  getChildren(): CloneResultItem[] { return this.pairs.map(pair => new CloneResultItem(pair)); }
  getTreeItem(element: CloneResultItem): vscode.TreeItem { return element; }
}

function config<T>(name: string): T { return vscode.workspace.getConfiguration("clonescope").get<T>(name)!; }
function baseUrl(): string { return config<string>("apiBaseUrl").replace(/\/$/, ""); }
function isSupported(uri: vscode.Uri): boolean {
  return uri.scheme === "file" && EXTENSIONS.has(uri.path.slice(uri.path.lastIndexOf(".")).toLowerCase());
}

async function api(context: vscode.ExtensionContext, path: string, init: RequestInit = {}): Promise<Response> {
  const token = await context.secrets.get(SECRET_KEY);
  if (!token) { throw new Error("Sign in to CloneScope first."); }
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  let response: Response;
  try { response = await fetch(`${baseUrl()}${path}`, { ...init, headers }); }
  catch { throw new Error("CloneScope API cannot be reached. Check clonescope.apiBaseUrl."); }
  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try { detail = (await response.json() as { detail?: string }).detail ?? detail; } catch { /* generic error only */ }
    if (response.status === 401) { await context.secrets.delete(SECRET_KEY); }
    throw new Error(detail);
  }
  return response;
}

async function setApiUrl(): Promise<void> {
  const current = baseUrl();
  const pick = await vscode.window.showQuickPick(
    [
      { label: "https://code-clones.onrender.com", description: "Deployed Cloud Backend (Render)" },
      { label: "http://localhost:8000", description: "Local Development Backend" },
      { label: "Custom URL...", description: "Enter a custom server URL" }
    ],
    { placeHolder: `Current CloneScope API URL: ${current}` }
  );
  if (!pick) { return; }
  let targetUrl = pick.label;
  if (pick.label === "Custom URL...") {
    const input = await vscode.window.showInputBox({
      prompt: "Enter CloneScope API base URL (e.g. http://localhost:8000)",
      value: current,
      ignoreFocusOut: true
    });
    if (!input) { return; }
    targetUrl = input.trim();
  }
  const cleanUrl = targetUrl.replace(/\/$/, "");
  await vscode.workspace.getConfiguration("clonescope").update("apiBaseUrl", cleanUrl, vscode.ConfigurationTarget.Global);
  vscode.window.showInformationMessage(`CloneScope API Base URL set to: ${cleanUrl}`);
}

async function registerAccount(context: vscode.ExtensionContext): Promise<void> {
  const target = baseUrl();
  const name = await vscode.window.showInputBox({ prompt: `Your Full Name (Registering on ${target})`, ignoreFocusOut: true });
  if (!name) { return; }
  const email = await vscode.window.showInputBox({ prompt: "Email address", ignoreFocusOut: true });
  if (!email) { return; }
  const password = await vscode.window.showInputBox({ prompt: "Password (minimum 6 characters)", password: true, ignoreFocusOut: true });
  if (!password) { return; }
  if (password.length < 6) {
    vscode.window.showErrorMessage("Password must be at least 6 characters.");
    return;
  }
  let response: Response;
  try {
    response = await fetch(`${target}/api/auth/register`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: name.trim(), email: email.trim(), password })
    });
  } catch {
    vscode.window.showErrorMessage(`Cannot reach CloneScope API at ${target}. Make sure the server is online or check clonescope.apiBaseUrl.`);
    return;
  }
  if (!response.ok) {
    let detail = `Registration failed (${response.status})`;
    try {
      const err = await response.json() as { detail?: string };
      if (err?.detail) { detail = err.detail; }
    } catch {}
    vscode.window.showErrorMessage(`Registration failed: ${detail}`);
    return;
  }
  const body = await response.json() as { access_token?: string };
  if (!body.access_token) {
    vscode.window.showErrorMessage("Registration returned no access token.");
    return;
  }
  await context.secrets.store(SECRET_KEY, body.access_token);
  vscode.window.showInformationMessage(`Account created! Signed in to CloneScope as ${email}.`);
}

async function signIn(context: vscode.ExtensionContext): Promise<void> {
  const target = baseUrl();
  const email = await vscode.window.showInputBox({ prompt: `CloneScope email (${target})`, ignoreFocusOut: true });
  if (!email) { return; }
  const password = await vscode.window.showInputBox({ prompt: "CloneScope password", password: true, ignoreFocusOut: true });
  if (!password) { return; }
  let response: Response;
  try {
    response = await fetch(`${target}/api/auth/login`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: email.trim(), password })
    });
  } catch {
    const choice = await vscode.window.showErrorMessage(
      `Cannot reach CloneScope API at ${target}. Check your internet connection or update your API URL setting.`,
      "Switch API URL"
    );
    if (choice === "Switch API URL") {
      await setApiUrl();
    }
    return;
  }
  if (!response.ok) {
    let detail = "Invalid email or password";
    try {
      const err = await response.json() as { detail?: string };
      if (err?.detail) { detail = err.detail; }
    } catch {}
    const choice = await vscode.window.showErrorMessage(
      `Sign-in failed on ${target}: ${detail}. If you don't have an account on this server yet, you can register one now.`,
      "Register New Account",
      "Switch API URL"
    );
    if (choice === "Register New Account") {
      await registerAccount(context);
    } else if (choice === "Switch API URL") {
      await setApiUrl();
    }
    return;
  }
  const body = await response.json() as { access_token?: string };
  if (!body.access_token) { throw new Error("CloneScope sign-in returned no access token."); }
  await context.secrets.store(SECRET_KEY, body.access_token);
  vscode.window.showInformationMessage(`Signed in to CloneScope (${target}).`);
}

async function submit(context: vscode.ExtensionContext, uris: vscode.Uri[]): Promise<string> {
  if (uris.length < 1) { throw new Error("Select at least one supported source file to compare."); }
  const form = new FormData();
  const paths: string[] = [];
  for (const uri of uris) {
    const content = await vscode.workspace.fs.readFile(uri);
    const relative = vscode.workspace.asRelativePath(uri, false).replace(/\\/g, "/");
    paths.push(relative);
    form.append("files", new Blob([content.buffer as ArrayBuffer]), relative);
  }
  form.set("paths_json", JSON.stringify(paths));
  form.set("threshold", String(config<number>("similarityThreshold")));
  const response = await api(context, "/api/detect", { method: "POST", body: form });
  return (await response.json() as { job_id: string }).job_id;
}

async function waitForJob(context: vscode.ExtensionContext, jobId: string): Promise<Job> {
  const deadline = Date.now() + 10 * 60 * 1000;
  while (Date.now() < deadline) {
    const job = await (await api(context, `/api/jobs/${encodeURIComponent(jobId)}`)).json() as Job;
    if (job.status === "done") { return job; }
    if (job.status === "failed") { throw new Error(job.error || "Clone analysis failed."); }
    await new Promise(resolve => setTimeout(resolve, 1500));
  }
  throw new Error("Clone analysis timed out. Open CloneScope in the web app to check this job.");
}

async function resolveUri(filePath: string): Promise<vscode.Uri | undefined> {
  const normalized = filePath.replace(/\\/g, "/");

  // 1. Direct absolute path check (e.g. D:/... or /home/...)
  if (/^[a-zA-Z]:\//.test(normalized) || normalized.startsWith("/")) {
    const directUri = vscode.Uri.file(normalized);
    try {
      await vscode.workspace.fs.stat(directUri);
      return directUri;
    } catch {}
  }

  // 2. Check all currently open/visible text editors
  const targetBase = normalized.split("/").pop()?.toLowerCase();
  for (const editor of vscode.window.visibleTextEditors) {
    const editorFs = editor.document.uri.fsPath.replace(/\\/g, "/").toLowerCase();
    const editorBase = editor.document.fileName.split(/[/\\]/).pop()?.toLowerCase();
    if (editorFs === normalized.toLowerCase() ||
        editorFs.endsWith("/" + normalized.toLowerCase()) ||
        (targetBase && editorBase === targetBase)) {
      return editor.document.uri;
    }
  }

  // 3. Search relative to each workspace folder
  const cleanRelative = normalized.replace(/^[a-zA-Z]:\//, "").replace(/^\/+/, "");
  for (const root of vscode.workspace.workspaceFolders ?? []) {
    const candidate = vscode.Uri.joinPath(root.uri, ...cleanRelative.split("/"));
    try {
      await vscode.workspace.fs.stat(candidate);
      return candidate;
    } catch {}

    if (targetBase) {
      const candidateBase = vscode.Uri.joinPath(root.uri, targetBase);
      try {
        await vscode.workspace.fs.stat(candidateBase);
        return candidateBase;
      } catch {}
    }
  }

  // 4. Try as direct file URI anyway
  try {
    const fallback = vscode.Uri.file(filePath);
    await vscode.workspace.fs.stat(fallback);
    return fallback;
  } catch {}

  return undefined;
}

const DECORATION_TYPES: Record<string, vscode.TextEditorDecorationType> = {
  "Type-1": vscode.window.createTextEditorDecorationType({
    backgroundColor: "rgba(16, 185, 129, 0.28)",
    border: "1px solid rgba(16, 185, 129, 0.8)",
    borderWidth: "1px 1px 1px 4px",
    borderRadius: "2px",
    overviewRulerColor: "rgba(16, 185, 129, 0.9)",
    overviewRulerLane: vscode.OverviewRulerLane.Full,
    isWholeLine: true,
  }),
  "Type-2": vscode.window.createTextEditorDecorationType({
    backgroundColor: "rgba(59, 130, 246, 0.28)",
    border: "1px solid rgba(59, 130, 246, 0.8)",
    borderWidth: "1px 1px 1px 4px",
    borderRadius: "2px",
    overviewRulerColor: "rgba(59, 130, 246, 0.9)",
    overviewRulerLane: vscode.OverviewRulerLane.Full,
    isWholeLine: true,
  }),
  "Type-3": vscode.window.createTextEditorDecorationType({
    backgroundColor: "rgba(245, 158, 11, 0.28)",
    border: "1px solid rgba(245, 158, 11, 0.8)",
    borderWidth: "1px 1px 1px 4px",
    borderRadius: "2px",
    overviewRulerColor: "rgba(245, 158, 11, 0.9)",
    overviewRulerLane: vscode.OverviewRulerLane.Full,
    isWholeLine: true,
  }),
  "Type-4": vscode.window.createTextEditorDecorationType({
    backgroundColor: "rgba(168, 85, 247, 0.28)",
    border: "1px solid rgba(168, 85, 247, 0.8)",
    borderWidth: "1px 1px 1px 4px",
    borderRadius: "2px",
    overviewRulerColor: "rgba(168, 85, 247, 0.9)",
    overviewRulerLane: vscode.OverviewRulerLane.Full,
    isWholeLine: true,
  }),
};

let activeDecorations = new Map<string, Map<string, vscode.DecorationOptions[]>>();
let outputChannel: vscode.OutputChannel;

function applyDecorationsToEditor(editor: vscode.TextEditor | undefined): void {
  if (!editor) { return; }
  const editorFs = editor.document.uri.fsPath.toLowerCase().replace(/\\/g, "/");
  const editorBase = editor.document.fileName.split(/[/\\]/).pop()?.toLowerCase();

  let typeMap: Map<string, vscode.DecorationOptions[]> | undefined;
  for (const [keyPath, map] of activeDecorations.entries()) {
    const normKey = keyPath.toLowerCase().replace(/\\/g, "/");
    const keyBase = normKey.split("/").pop()?.toLowerCase();
    if (normKey === editorFs || normKey.endsWith("/" + editorBase) || (editorBase && editorBase === keyBase)) {
      typeMap = map;
      break;
    }
  }

  for (const [ctype, decType] of Object.entries(DECORATION_TYPES)) {
    const options = typeMap?.get(ctype) ?? [];
    editor.setDecorations(decType, options);
  }
}

async function showPair(pair: ClonePair): Promise<void> {
  const uriA = await resolveUri(pair.file_a);
  const uriB = await resolveUri(pair.file_b);
  if (!uriA) {
    vscode.window.showWarningMessage(`Could not locate ${pair.file_a} in this workspace.`);
    return;
  }

  if (uriB && uriA.toString() !== uriB.toString()) {
    const docA = await vscode.workspace.openTextDocument(uriA);
    const editorA = await vscode.window.showTextDocument(docA, vscode.ViewColumn.One);
    const rangeA = new vscode.Range(Math.max(0, pair.lines_a[0] - 1), 0, Math.max(0, pair.lines_a[1] - 1), Number.MAX_SAFE_INTEGER);
    editorA.selection = new vscode.Selection(rangeA.start, rangeA.end);
    editorA.revealRange(rangeA, vscode.TextEditorRevealType.InCenter);

    const docB = await vscode.workspace.openTextDocument(uriB);
    const editorB = await vscode.window.showTextDocument(docB, vscode.ViewColumn.Beside);
    const rangeB = new vscode.Range(Math.max(0, pair.lines_b[0] - 1), 0, Math.max(0, pair.lines_b[1] - 1), Number.MAX_SAFE_INTEGER);
    editorB.selection = new vscode.Selection(rangeB.start, rangeB.end);
    editorB.revealRange(rangeB, vscode.TextEditorRevealType.InCenter);
    return;
  }

  const document = await vscode.workspace.openTextDocument(uriA);
  const editor = await vscode.window.showTextDocument(document);
  const range = new vscode.Range(Math.max(0, pair.lines_a[0] - 1), 0, Math.max(0, pair.lines_a[1] - 1), Number.MAX_SAFE_INTEGER);
  editor.selection = new vscode.Selection(range.start, range.end);
  editor.revealRange(range, vscode.TextEditorRevealType.InCenter);
}

async function publishResults(job: Job, provider: ResultsProvider, diagnostics: vscode.DiagnosticCollection): Promise<void> {
  const pairs = job.clone_pairs ?? [];
  provider.setResults(pairs);
  diagnostics.clear();
  activeDecorations.clear();

  const groupedDiagnostics = new Map<string, vscode.Diagnostic[]>();

  for (const pair of pairs) {
    const simPercent = Math.round(pair.similarity * 100);
    const instances = [
      { file: pair.file_a, lines: pair.lines_a, otherFile: pair.file_b, otherLines: pair.lines_b },
      { file: pair.file_b, lines: pair.lines_b, otherFile: pair.file_a, otherLines: pair.lines_a }
    ] as const;

    for (const inst of instances) {
      if (!Array.isArray(inst.lines) || inst.lines.length < 2) { continue; }
      const uri = await resolveUri(inst.file);
      if (!uri) { continue; }
      const canonicalKey = uri.fsPath.toLowerCase().replace(/\\/g, "/");
      const startLine = Math.max(0, inst.lines[0] - 1);
      const endLine = Math.max(startLine, inst.lines[1] - 1);
      const range = new vscode.Range(startLine, 0, endLine, Number.MAX_SAFE_INTEGER);

      // 1. Diagnostics (for Problems tab)
      const diagnostic = new vscode.Diagnostic(
        range,
        `${pair.clone_type}: ${simPercent}% similar code (cloned with ${inst.otherFile}:${inst.otherLines[0]}-${inst.otherLines[1]})`,
        vscode.DiagnosticSeverity.Information
      );
      diagnostic.source = "CloneScope";
      const diagEntries = groupedDiagnostics.get(uri.toString()) ?? [];
      diagEntries.push(diagnostic);
      groupedDiagnostics.set(uri.toString(), diagEntries);

      // 2. Editor Line Highlighting Decorations + Rich Hover
      const hover = new vscode.MarkdownString();
      hover.isTrusted = true;
      hover.appendMarkdown(`### 🔍 **CloneScope: ${pair.clone_type} Clone (${simPercent}%)**\n\n`);
      hover.appendMarkdown(`* **Cloned With:** \`${inst.otherFile}\` (Lines ${inst.otherLines[0]}–${inst.otherLines[1]})\n`);
      hover.appendMarkdown(`* **Code Similarity:** \`${simPercent}%\`\n`);
      if (pair.description) {
        hover.appendMarkdown(`* **Details:** ${pair.description}\n`);
      }

      if (!activeDecorations.has(canonicalKey)) {
        activeDecorations.set(canonicalKey, new Map<string, vscode.DecorationOptions[]>());
      }
      const fileDecMap = activeDecorations.get(canonicalKey)!;
      const typeOptions = fileDecMap.get(pair.clone_type) ?? [];
      typeOptions.push({ range, hoverMessage: hover });
      fileDecMap.set(pair.clone_type, typeOptions);
    }
  }

  for (const [key, entries] of groupedDiagnostics) {
    diagnostics.set(vscode.Uri.parse(key), entries);
  }

  // Apply visual highlights to all currently open/visible editors immediately
  vscode.window.visibleTextEditors.forEach(editor => applyDecorationsToEditor(editor));

  // 3. Print formatted report in Output Channel (Terminal / Output Panel)
  outputChannel.clear();
  outputChannel.appendLine("================================================================================");
  outputChannel.appendLine("                     CLONESCOPE CODE CLONE DETECTION REPORT                     ");
  outputChannel.appendLine("================================================================================");
  outputChannel.appendLine(`Scan Completed: ${new Date().toLocaleString()}`);
  outputChannel.appendLine(`API Server    : ${baseUrl()}`);
  outputChannel.appendLine(`Total Clones  : ${pairs.length} clone pair(s) found`);
  outputChannel.appendLine("--------------------------------------------------------------------------------");
  outputChannel.appendLine("");

  if (pairs.length === 0) {
    outputChannel.appendLine("No clone pairs exceeded the similarity threshold in this analysis.");
  } else {
    pairs.forEach((pair, idx) => {
      const simPercent = Math.round(pair.similarity * 100);
      const tokPercent = Math.round((pair.token_sim ?? pair.similarity) * 100);
      outputChannel.appendLine(`[PAIR #${idx + 1}]  ${pair.clone_type.toUpperCase()} CLONE  |  Similarity: ${simPercent}%  |  Token Overlap: ${tokPercent}%`);
      outputChannel.appendLine(`  ├── Code Region A: ${pair.file_a} (Lines ${pair.lines_a[0]} - ${pair.lines_a[1]})`);
      outputChannel.appendLine(`  ├── Code Region B: ${pair.file_b} (Lines ${pair.lines_b[0]} - ${pair.lines_b[1]})`);
      if (pair.description) {
        outputChannel.appendLine(`  └── Description  : ${pair.description}`);
      }
      outputChannel.appendLine("");
    });

    outputChannel.appendLine("================================================================================");
    outputChannel.appendLine("💡 TIP: Cloned lines are highlighted with colored backgrounds in the editor.");
    outputChannel.appendLine("   Hover over any highlighted line for instant details, or click a pair");
    outputChannel.appendLine("   in the 'CloneScope' Explorer sidebar to open side-by-side comparison.");
    outputChannel.appendLine("================================================================================");
  }

  // Automatically reveal the report in the bottom panel
  outputChannel.show(true);

  vscode.window.showInformationMessage(`CloneScope found ${pairs.length} clone pair${pairs.length === 1 ? "" : "s"}. Details shown in Output panel.`);
}

async function analyze(context: vscode.ExtensionContext, provider: ResultsProvider, diagnostics: vscode.DiagnosticCollection, uris: vscode.Uri[]): Promise<void> {
  await vscode.window.withProgress({ location: vscode.ProgressLocation.Notification, title: "CloneScope: analyzing code", cancellable: false }, async progress => {
    progress.report({ message: "Uploading supported source files…" });
    const jobId = await submit(context, uris);
    progress.report({ message: "Comparing code…" });
    const job = await waitForJob(context, jobId);
    job.id = jobId;
    latestCompletedJob = job;
    await publishResults(job, provider, diagnostics);
  });
}

async function supportedFilesIn(root: vscode.Uri | undefined): Promise<vscode.Uri[]> {
  const maximum = config<number>("maxFiles");
  const include: vscode.GlobPattern = root
    ? new vscode.RelativePattern(root, "**/*.{py,java,c,h}")
    : "**/*.{py,java,c,h}";
  const exclude: vscode.GlobPattern = root
    ? new vscode.RelativePattern(root, "**/{.git,node_modules,dist,build,.venv,venv,__pycache__}/**")
    : IGNORED_GLOB;
  const files = await vscode.workspace.findFiles(include, exclude, maximum + 1);
  if (files.length > maximum) {
    throw new Error(`Selection has more supported files than clonescope.maxFiles (${maximum}). Narrow the folder or raise that setting.`);
  }
  if (!files.length) {
    throw new Error("No supported .py, .java, .c, or .h files were found in this selection.");
  }
  return files;
}

let latestCompletedJob: Job | undefined;

function languageFor(filename: string): string {
  if (filename.endsWith(".py")) { return "python"; }
  if (filename.endsWith(".java")) { return "java"; }
  if (filename.endsWith(".c") || filename.endsWith(".h")) { return "c"; }
  return "plaintext";
}

function requireCompletedJob(): Job {
  if (!latestCompletedJob?.id) {
    throw new Error("Run a CloneScope analysis first, then preview or download its refactor package.");
  }
  return latestCompletedJob;
}

async function chooseType4Approvals(job: Job): Promise<string[]> {
  const candidates = (job.clone_pairs ?? []).filter(pair => pair.clone_type === "Type-4" && pair.id);
  if (!candidates.length) { return []; }
  const selected = await vscode.window.showQuickPick(candidates.map(pair => ({
    label: `${pair.file_a}:${pair.lines_a[0]} ↔ ${pair.file_b}:${pair.lines_b[0]}`,
    description: "Type-4 candidate — requires your approval",
    detail: pair.description ?? "Semantic candidate",
    picked: false,
    pair,
  })), {
    title: "Approve Type-4 refactor candidates",
    placeHolder: "Select only candidates you have reviewed. Type-1–3 safe changes are handled automatically.",
    canPickMany: true,
    ignoreFocusOut: true,
  });
  return selected?.map(item => item.pair.id!).filter(Boolean) ?? [];
}

async function getRefactorPreview(context: vscode.ExtensionContext, job: Job, approvals: string[]): Promise<RefactorPreview> {
  const response = await api(context, `/api/jobs/${encodeURIComponent(job.id!)}/refactor-preview`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ approved_type4_ids: approvals }),
  });
  return await response.json() as RefactorPreview;
}

async function previewRefactor(context: vscode.ExtensionContext): Promise<void> {
  const job = requireCompletedJob();
  await vscode.window.withProgress({ location: vscode.ProgressLocation.Notification, title: "CloneScope: preparing refactor preview" }, async () => {
    const approvals = await chooseType4Approvals(job);
    const preview = await getRefactorPreview(context, job, approvals);
    if (!preview.files.length) {
      vscode.window.showInformationMessage("CloneScope found no safe automatic rewrite for this analysis. The downloadable package will include a review report.");
      return;
    }
    for (const file of preview.files) {
      const document = await vscode.workspace.openTextDocument({ content: file.content, language: languageFor(file.filename) });
      await vscode.window.showTextDocument(document, { preview: true, preserveFocus: true, viewColumn: vscode.ViewColumn.Beside });
    }
    vscode.window.showInformationMessage(`Opened ${preview.files.length} generated preview${preview.files.length === 1 ? "" : "s"}. Originals have not been changed.`);
  });
}

async function downloadRefactorPackage(context: vscode.ExtensionContext): Promise<void> {
  const job = requireCompletedJob();
  await vscode.window.withProgress({ location: vscode.ProgressLocation.Notification, title: "CloneScope: building improved-code package" }, async () => {
    const approvals = await chooseType4Approvals(job);
    const response = await api(context, `/api/jobs/${encodeURIComponent(job.id!)}/refactor-package`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ approved_type4_ids: approvals }),
    });
    const suggested = vscode.workspace.workspaceFolders?.[0]
      ? vscode.Uri.joinPath(vscode.workspace.workspaceFolders[0].uri, "clonescope-improved-code.zip")
      : undefined;
    const destination = await vscode.window.showSaveDialog({
      title: "Save CloneScope improved code package",
      defaultUri: suggested,
      filters: { "ZIP archive": ["zip"] },
      saveLabel: "Save improved code",
    });
    if (!destination) { return; }
    await vscode.workspace.fs.writeFile(destination, new Uint8Array(await response.arrayBuffer()));
    vscode.window.showInformationMessage(`Saved reviewed CloneScope package to ${destination.fsPath}. Run the project's tests before replacing source files.`);
  });
}

export function activate(context: vscode.ExtensionContext): void {
  const provider = new ResultsProvider();
  const diagnostics = vscode.languages.createDiagnosticCollection("clonescope");
  outputChannel = vscode.window.createOutputChannel("CloneScope");

  context.subscriptions.push(
    diagnostics,
    outputChannel,
    ...Object.values(DECORATION_TYPES),
    vscode.window.createTreeView("clonescope.results", { treeDataProvider: provider }),
    vscode.window.onDidChangeActiveTextEditor(editor => applyDecorationsToEditor(editor)),
    vscode.workspace.onDidChangeTextDocument(event => {
      const editor = vscode.window.activeTextEditor;
      if (editor && editor.document === event.document) {
        applyDecorationsToEditor(editor);
      }
    })
  );

  const run = (action: () => Promise<void>) => () => action().catch(error => vscode.window.showErrorMessage(error instanceof Error ? error.message : "CloneScope failed."));

  context.subscriptions.push(
    vscode.commands.registerCommand("clonescope.signIn", run(() => signIn(context))),
    vscode.commands.registerCommand("clonescope.register", run(() => registerAccount(context))),
    vscode.commands.registerCommand("clonescope.setApiUrl", run(() => setApiUrl())),
    vscode.commands.registerCommand("clonescope.signOut", run(async () => { await context.secrets.delete(SECRET_KEY); vscode.window.showInformationMessage("Signed out of CloneScope."); })),
    vscode.commands.registerCommand("clonescope.openPair", (pair: ClonePair) => showPair(pair)),
    vscode.commands.registerCommand("clonescope.showOutput", () => outputChannel.show()),
    vscode.commands.registerCommand("clonescope.analyzeActiveFile", run(async () => {
      const active = vscode.window.activeTextEditor?.document.uri;
      if (!active || !isSupported(active)) { throw new Error("Open a supported .py, .java, .c, or .h file first."); }
      await analyze(context, provider, diagnostics, [active]);
    })),
    vscode.commands.registerCommand("clonescope.analyzeFolder", run(async (selected?: vscode.Uri) => {
      let folder = selected;
      if (!folder) {
        const choice = await vscode.window.showOpenDialog({
          canSelectFiles: false,
          canSelectFolders: true,
          canSelectMany: false,
          openLabel: "Analyze this folder",
          defaultUri: vscode.workspace.workspaceFolders?.[0]?.uri,
        });
        folder = choice?.[0];
      }
      if (!folder || folder.scheme !== "file") {
        throw new Error("Choose a local folder to analyze.");
      }
      const details = await vscode.workspace.fs.stat(folder);
      // The Explorer action is also available when a file is right-clicked;
      // in that case scan its containing folder rather than failing silently.
      if ((details.type & vscode.FileType.Directory) === 0) {
        folder = vscode.Uri.file(path.dirname(folder.fsPath));
      }
      await analyze(context, provider, diagnostics, await supportedFilesIn(folder));
    })),
    vscode.commands.registerCommand("clonescope.analyzeWorkspace", run(async () => {
      await analyze(context, provider, diagnostics, await supportedFilesIn(undefined));
    })),
    vscode.commands.registerCommand("clonescope.previewRefactor", run(() => previewRefactor(context))),
    vscode.commands.registerCommand("clonescope.downloadRefactorPackage", run(() => downloadRefactorPackage(context))),
    vscode.commands.registerCommand("clonescope.showResults", run(async () => { await vscode.commands.executeCommand("workbench.view.explorer"); }))
  );
}

export function deactivate(): void { /* VS Code disposes subscriptions. */ }
