'use client';

import { useState, useRef, useMemo, Fragment } from 'react';
import {
  Upload, FileText, Database, Brain, CheckCircle, AlertCircle,
  Loader2, Trash2, Download, X, ChevronRight, Sparkles, Filter,
  ArrowLeft, Zap, Shield, FileSpreadsheet
} from 'lucide-react';

interface DataIssue {
  type: string;
  severity: 'high' | 'medium' | 'low';
  column: string;
  row?: number;
  description: string;
  suggestion: string;
  explanation?: string;
  details?: Record<string, unknown>;
}

interface CleaningResult {
  originalRows: number;
  cleanedRows: number;
  issuesFound: number;
  issuesFixed: number;
  issues: DataIssue[];
  preview: Record<string, unknown>[];
  downloadUrl?: string;
}

interface ProfileColumn {
  name: string;
  inferred_type: string;
  count: number;
  missing: number;
  missing_pct: number;
  unique: number;
  cardinality: number;
  stats?: Record<string, number> | null;
  top_values?: { value: string; count: number }[] | null;
  samples: string[];
}

interface DatasetProfile {
  rows: number;
  columns: number;
  total_cells: number;
  missing_cells: number;
  missing_pct: number;
  duplicate_rows: number;
  numeric_columns: number;
  categorical_columns: number;
  column_profiles: ProfileColumn[];
}

interface UploadResponse {
  file_id: string;
  filename: string;
  rows: number;
  columns: string[];
  preview: Record<string, unknown>[];
  profile?: DatasetProfile | null;
}

interface MetricSet {
  precision?: number;
  recall?: number;
  f1?: number;
  tp?: number;
  fp?: number;
  fn?: number;
}

interface EvaluationResult {
  benchmark: {
    rows: number;
    columns: number;
    seed: number;
    corruption: Record<string, number>;
  };
  detection: {
    overall: MetricSet;
    by_category: Record<string, MetricSet>;
    outliers_all_numeric_columns: MetricSet;
    outlier_scope_note: string;
    scoring_scope: string;
    total_issues_flagged: number;
  };
  repair: {
    overall: { injected: number; repaired: number; accuracy: number; criteria: string };
    by_category: Record<string, { injected: number; repaired: number; accuracy: number; numeric_mean_abs_pct_error?: number | null }>;
  };
  downstream: {
    task: string;
    models: Record<string, {
      dirty_accuracy: number;
      cleaned_accuracy: number;
      pristine_accuracy: number;
      improvement: number;
    }>;
  };
  models_used: Record<string, unknown>;
}

type SeverityFilter = 'all' | 'high' | 'medium' | 'low';

const STEPS = [
  { id: 'upload', label: 'Upload' },
  { id: 'analyze', label: 'Analyze' },
  { id: 'review', label: 'Review' },
  { id: 'results', label: 'Done' },
] as const;

const SAMPLE_DATA = [
  { name: 'Employees (Dirty)', desc: '30 rows · duplicates, missing values, ML outliers', file: '/dummy_db/employees_dirty.csv', icon: Database },
  { name: 'Customers (Clean)', desc: '15 rows · clean reference data', file: '/dummy_db/customers.csv', icon: FileText },
  { name: 'Orders (Mixed)', desc: '30 rows · missing & invalid values', file: '/dummy_db/orders_dirty.csv', icon: FileSpreadsheet },
] as const;

const SEVERITY_STYLES: Record<string, string> = {
  high: 'bg-red-50 text-red-700 border-red-200 dark:bg-red-950/50 dark:text-red-300 dark:border-red-900',
  medium: 'bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:border-amber-900',
  low: 'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/50 dark:text-emerald-300 dark:border-emerald-900',
};

const SEVERITY_DOT: Record<string, string> = {
  high: 'bg-red-500',
  medium: 'bg-amber-500',
  low: 'bg-emerald-500',
};

export default function Home() {
  const [step, setStep] = useState<'upload' | 'analyze' | 'review' | 'results'>('upload');
  const [file, setFile] = useState<File | null>(null);
  const [fileId, setFileId] = useState<string | null>(null);
  const [isProcessing, setIsProcessing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CleaningResult | null>(null);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [severityFilter, setSeverityFilter] = useState<SeverityFilter>('all');
  const [isDragOver, setIsDragOver] = useState(false);
  const [fixedIds, setFixedIds] = useState<Set<number>>(new Set());
  const [profile, setProfile] = useState<DatasetProfile | null>(null);
  const [showProfile, setShowProfile] = useState(false);
  const [explanations, setExplanations] = useState<Record<number, string>>({});
  const [explainStatus, setExplainStatus] = useState<'idle' | 'loading' | 'done' | 'unavailable'>('idle');
  const [overrides, setOverrides] = useState<Record<number, string>>({});
  const [editingIdx, setEditingIdx] = useState<number | null>(null);
  const [editValue, setEditValue] = useState('');
  const [evalData, setEvalData] = useState<EvaluationResult | null>(null);
  const [evalLoading, setEvalLoading] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const stepIndex = STEPS.findIndex(s => s.id === step);

  const filteredIssues = useMemo(() => {
    if (!result) return [];
    return result.issues
      .map((issue, idx) => ({ issue, idx }))
      .filter(({ issue }) => severityFilter === 'all' || issue.severity === severityFilter);
  }, [result, severityFilter]);

  const severityCounts = useMemo(() => {
    if (!result) return { high: 0, medium: 0, low: 0 };
    return result.issues.reduce(
      (acc, i) => ({ ...acc, [i.severity]: acc[i.severity] + 1 }),
      { high: 0, medium: 0, low: 0 }
    );
  }, [result]);

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files?.[0]) {
      setFile(e.target.files[0]);
      setError(null);
    }
  };

  const uploadFile = async (f: File): Promise<UploadResponse> => {
    const formData = new FormData();
    formData.append('file', f);
    const response = await fetch('/api/upload', { method: 'POST', body: formData });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || 'Failed to upload file');
    return data;
  };

  const runAnalysis = async (f: File) => {
    setIsProcessing(true);
    setError(null);
    setStep('analyze');
    try {
      const uploadResult = await uploadFile(f);
      setFileId(uploadResult.file_id);
      setProfile(uploadResult.profile ?? null);
      setExplanations({});
      setOverrides({});
      setExplainStatus('idle');

      const analyzeResponse = await fetch(`/api/analyze/${uploadResult.file_id}`, { method: 'POST' });
      const analyzeData = await analyzeResponse.json();
      if (!analyzeResponse.ok) throw new Error(analyzeData.detail || 'Failed to analyze file');

      setResult({
        originalRows: uploadResult.rows,
        cleanedRows: uploadResult.rows,
        issuesFound: analyzeData.length,
        issuesFixed: 0,
        issues: analyzeData,
        preview: uploadResult.preview,
      });
      setSelected(new Set(analyzeData.map((_: unknown, i: number) => i)));
      setStep('review');

      // Fire-and-forget: LLM explanation layer (synopsis Objective 5).
      // The UI never blocks on it; issues fall back to their rule-based
      // description + suggestion if the model is slow or unavailable.
      void fetchExplanations(uploadResult.file_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'An error occurred');
      setStep('upload');
    } finally {
      setIsProcessing(false);
    }
  };

  const fetchExplanations = async (id: string) => {
    setExplainStatus('loading');
    try {
      const response = await fetch(`/api/explain/${id}`, { method: 'POST' });
      const data = await response.json();
      if (response.ok && data.explanations && Object.keys(data.explanations).length > 0) {
        const mapped: Record<number, string> = {};
        for (const [k, v] of Object.entries(data.explanations as Record<string, string>)) {
          mapped[Number(k)] = v;
        }
        setExplanations(mapped);
        setExplainStatus('done');
      } else {
        setExplainStatus('unavailable');
      }
    } catch {
      setExplainStatus('unavailable');
    }
  };

  const handleRunEval = async () => {
    setEvalLoading(true);
    setError(null);
    try {
      const response = await fetch('/api/evaluate', { method: 'POST' });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'Evaluation failed');
      setEvalData(data as EvaluationResult);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Evaluation failed');
    } finally {
      setEvalLoading(false);
    }
  };

  const handleAnalyze = () => {
    if (file) runAnalysis(file);
  };

  const handleSample = async (sampleFile: string) => {
    try {
      const response = await fetch(sampleFile);
      if (!response.ok) throw new Error('Failed to fetch sample data');
      const text = await response.text();
      const f = new File([text], sampleFile.split('/').pop() || 'sample.csv', { type: 'text/csv' });
      setFile(f);
      await runAnalysis(f);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load sample data');
    }
  };

  const handleClean = async () => {
    if (!result || !fileId) return;
    setIsProcessing(true);
    setError(null);
    try {
      const cleanResponse = await fetch(`/api/clean/${fileId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          selected_issue_indices: Array.from(selected),
          auto_fix_all: false,
          // Human-in-the-loop modifications (synopsis Objective 6): the
          // reviewer's own values override the computed fixes.
          overrides: Object.entries(overrides).map(([idx, value]) => ({
            issue_index: Number(idx),
            value,
          })),
        }),
      });
      const cleanData = await cleanResponse.json();
      if (!cleanResponse.ok) throw new Error(cleanData.detail || 'Failed to clean file');

      setFixedIds(selected);
      setResult(prev => prev ? {
        ...prev,
        cleanedRows: cleanData.cleaned_rows,
        issuesFixed: cleanData.issues_fixed,
        preview: cleanData.preview,
        downloadUrl: cleanData.download_url,
      } : null);
      setStep('results');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'An error occurred');
    } finally {
      setIsProcessing(false);
    }
  };

  const handleDownload = async () => {
    if (!fileId) return;
    try {
      const response = await fetch(`/api/download/${fileId}?format=csv`);
      if (!response.ok) {
        const data = await response.json();
        throw new Error(data.detail || 'Failed to download file');
      }
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'cleaned_data.csv';
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to download');
    }
  };

  const reset = () => {
    setStep('upload');
    setFile(null);
    setFileId(null);
    setResult(null);
    setSelected(new Set());
    setFixedIds(new Set());
    setError(null);
    setSeverityFilter('all');
    setProfile(null);
    setShowProfile(false);
    setExplanations({});
    setExplainStatus('idle');
    setOverrides({});
    setEditingIdx(null);
    setEditValue('');
  };

  const toggleIssue = (idx: number) => {
    const next = new Set(selected);
    next.has(idx) ? next.delete(idx) : next.add(idx);
    setSelected(next);
  };

  const startEdit = (idx: number) => {
    setEditingIdx(idx);
    setEditValue(overrides[idx] ?? '');
  };

  const saveEdit = () => {
    if (editingIdx === null) return;
    setOverrides(prev => ({ ...prev, [editingIdx]: editValue }));
    setSelected(prev => new Set(prev).add(editingIdx)); // editing implies approval
    setEditingIdx(null);
  };

  const visibleIdxs = filteredIssues.map(({ idx }) => idx);
  const allVisibleSelected = visibleIdxs.length > 0 && visibleIdxs.every(i => selected.has(i));

  const toggleSelectAllVisible = () => {
    const next = new Set(selected);
    if (allVisibleSelected) visibleIdxs.forEach(i => next.delete(i));
    else visibleIdxs.forEach(i => next.add(i));
    setSelected(next);
  };

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100">
      {/* Header */}
      <header className="sticky top-0 z-40 border-b border-slate-200/80 dark:border-slate-800 bg-white/80 dark:bg-slate-950/80 backdrop-blur-xl">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <button onClick={reset} className="flex items-center gap-2.5 shrink-0 group">
            <span className="w-9 h-9 rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 flex items-center justify-center shadow-lg shadow-indigo-500/25 group-hover:shadow-indigo-500/40 transition-shadow">
              <Sparkles className="h-5 w-5 text-white" />
            </span>
            <div className="text-left hidden sm:block">
              <div className="font-bold text-[15px] leading-tight">AI Data Cleaner</div>
              <div className="text-[11px] text-slate-500 dark:text-slate-400 leading-tight">ML-powered data cleaning</div>
            </div>
          </button>

          {/* Step indicator */}
          <nav className="flex items-center gap-1 sm:gap-2 overflow-x-auto">
            {STEPS.map((s, i) => {
              const state = i < stepIndex ? 'done' : i === stepIndex ? 'active' : 'todo';
              return (
                <div key={s.id} className="flex items-center gap-1 sm:gap-2">
                  <div
                    className={`flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-full text-xs font-semibold whitespace-nowrap transition-all ${
                      state === 'active'
                        ? 'bg-indigo-600 text-white shadow-lg shadow-indigo-500/30'
                        : state === 'done'
                        ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300'
                        : 'bg-slate-100 text-slate-400 dark:bg-slate-800/60 dark:text-slate-500'
                    }`}
                  >
                    {state === 'done' ? (
                      <CheckCircle className="h-3.5 w-3.5" />
                    ) : (
                      <span className="w-4 h-4 rounded-full bg-white/20 dark:bg-black/20 flex items-center justify-center text-[10px]">
                        {i + 1}
                      </span>
                    )}
                    <span className="hidden sm:inline">{s.label}</span>
                  </div>
                  {i < STEPS.length - 1 && (
                    <ChevronRight className={`h-3.5 w-3.5 ${state === 'done' ? 'text-emerald-500' : 'text-slate-300 dark:text-slate-600'}`} />
                  )}
                </div>
              );
            })}
          </nav>
        </div>
      </header>

      {/* Error toast */}
      {error && (
        <div className="fixed top-20 left-1/2 -translate-x-1/2 z-50 w-[calc(100%-2rem)] max-w-md animate-in fade-in slide-in-from-top-2">
          <div className="flex items-start gap-3 p-4 bg-red-50 dark:bg-red-950/80 border border-red-200 dark:border-red-900 rounded-xl shadow-xl shadow-red-500/10">
            <AlertCircle className="h-5 w-5 text-red-600 dark:text-red-400 shrink-0 mt-0.5" />
            <p className="text-sm text-red-700 dark:text-red-200 flex-1">{error}</p>
            <button onClick={() => setError(null)} className="text-red-400 hover:text-red-600 transition-colors">
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}

      <main className="max-w-6xl mx-auto px-4 sm:px-6 py-8 sm:py-12">
        {/* ── Step 1: Upload ── */}
        {step === 'upload' && (
          <div className="max-w-2xl mx-auto animate-in fade-in duration-300">
            <div className="text-center mb-8">
              <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-indigo-50 dark:bg-indigo-950/50 text-indigo-600 dark:text-indigo-400 text-xs font-semibold mb-4 border border-indigo-100 dark:border-indigo-900">
                <Zap className="h-3.5 w-3.5" /> ML-Powered · Isolation Forest · LOF · Fuzzy Matching
              </div>
              <h1 className="text-3xl sm:text-4xl font-extrabold tracking-tight mb-3">
                Clean your data in seconds
              </h1>
              <p className="text-slate-500 dark:text-slate-400 text-base sm:text-lg">
                Upload a CSV or JSON file — unsupervised ML models find the issues, you approve every fix
              </p>
            </div>

            <div
              onClick={() => fileInputRef.current?.click()}
              onDragOver={e => { e.preventDefault(); setIsDragOver(true); }}
              onDragLeave={() => setIsDragOver(false)}
              onDrop={e => {
                e.preventDefault();
                setIsDragOver(false);
                if (e.dataTransfer.files?.[0]) {
                  setFile(e.dataTransfer.files[0]);
                  setError(null);
                }
              }}
              className={`relative cursor-pointer rounded-2xl border-2 border-dashed p-10 sm:p-14 text-center transition-all duration-200 ${
                isDragOver
                  ? 'border-indigo-500 bg-indigo-50 dark:bg-indigo-950/30 scale-[1.01]'
                  : file
                  ? 'border-emerald-400 bg-emerald-50/50 dark:bg-emerald-950/20'
                  : 'border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 hover:border-indigo-400 hover:bg-indigo-50/50 dark:hover:bg-indigo-950/20'
              }`}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".csv,.json"
                className="hidden"
                onChange={handleFileSelect}
              />
              {file ? (
                <div className="flex flex-col items-center gap-3">
                  <div className="w-14 h-14 rounded-2xl bg-emerald-100 dark:bg-emerald-950 flex items-center justify-center">
                    <FileText className="h-7 w-7 text-emerald-600 dark:text-emerald-400" />
                  </div>
                  <div>
                    <p className="font-semibold text-lg">{file.name}</p>
                    <p className="text-sm text-slate-500 dark:text-slate-400">
                      {(file.size / 1024).toFixed(1)} KB · Ready to analyze
                    </p>
                  </div>
                  <button
                    onClick={e => { e.stopPropagation(); setFile(null); }}
                    className="inline-flex items-center gap-1.5 text-sm text-red-600 hover:text-red-700 dark:text-red-400 font-medium"
                  >
                    <Trash2 className="h-4 w-4" /> Remove
                  </button>
                </div>
              ) : (
                <div className="flex flex-col items-center gap-3">
                  <div className="w-14 h-14 rounded-2xl bg-indigo-100 dark:bg-indigo-950 flex items-center justify-center">
                    <Upload className="h-7 w-7 text-indigo-600 dark:text-indigo-400" />
                  </div>
                  <div>
                    <p className="font-semibold text-lg">Drop your file here</p>
                    <p className="text-sm text-slate-500 dark:text-slate-400">or click to browse · CSV, JSON up to 100MB</p>
                  </div>
                </div>
              )}
            </div>

            <button
              onClick={handleAnalyze}
              disabled={!file || isProcessing}
              className="w-full mt-6 py-3.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:bg-slate-200 disabled:text-slate-400 dark:disabled:bg-slate-800 text-white font-semibold text-base shadow-lg shadow-indigo-500/25 hover:shadow-indigo-500/40 transition-all disabled:shadow-none active:scale-[0.99] flex items-center justify-center gap-2"
            >
              {isProcessing ? (
                <><Loader2 className="h-5 w-5 animate-spin" /> Processing…</>
              ) : (
                <><Sparkles className="h-5 w-5" /> Start AI Analysis</>
              )}
            </button>

            {/* Samples */}
            <div className="mt-10 pt-8 border-t border-slate-200 dark:border-slate-800">
              <p className="text-center text-sm font-medium text-slate-500 dark:text-slate-400 mb-4">
                No file? Try a sample dataset
              </p>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                {SAMPLE_DATA.map(s => (
                  <button
                    key={s.name}
                    onClick={() => handleSample(s.file)}
                    disabled={isProcessing}
                    className="text-left p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 hover:border-indigo-300 dark:hover:border-indigo-700 hover:shadow-md transition-all disabled:opacity-50 group"
                  >
                    <s.icon className="h-5 w-5 text-indigo-600 dark:text-indigo-400 mb-2 group-hover:scale-110 transition-transform" />
                    <div className="font-semibold text-sm mb-1">{s.name}</div>
                    <div className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">{s.desc}</div>
                  </button>
                ))}
              </div>
            </div>

            {/* System evaluation — synthetic-corruption benchmark (Obj. 7) */}
            <div className="mt-8 pt-8 border-t border-slate-200 dark:border-slate-800">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
                <div>
                  <p className="text-sm font-semibold flex items-center gap-1.5">
                    <Shield className="h-4 w-4 text-indigo-500" />
                    System evaluation
                  </p>
                  <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                    Synthetic-corruption benchmark: detection precision/recall, repair accuracy &amp; downstream model training (dirty vs cleaned)
                  </p>
                </div>
                <button
                  onClick={handleRunEval}
                  disabled={evalLoading}
                  className="shrink-0 px-4 py-2 rounded-lg bg-slate-900 dark:bg-white text-white dark:text-slate-900 text-sm font-semibold hover:opacity-90 disabled:opacity-50 transition-opacity flex items-center justify-center gap-2"
                >
                  {evalLoading ? (
                    <><Loader2 className="h-4 w-4 animate-spin" /> Running benchmark…</>
                  ) : (
                    <><Brain className="h-4 w-4" /> {evalData ? 'Re-run benchmark' : 'Run benchmark'}</>
                  )}
                </button>
              </div>

              {evalData && (
                <div className="space-y-4 animate-in fade-in duration-300">
                  {/* Headline metrics */}
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    {[
                      { label: 'Detection Precision', value: evalData.detection.overall.precision },
                      { label: 'Detection Recall', value: evalData.detection.overall.recall },
                      { label: 'Detection F1', value: evalData.detection.overall.f1 },
                      { label: 'Repair Accuracy', value: evalData.repair.overall.accuracy },
                    ].map(m => (
                      <div key={m.label} className="p-3 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-center">
                        <div className="text-xs font-medium text-slate-500 dark:text-slate-400 mb-1">{m.label}</div>
                        <div className="text-2xl font-bold text-indigo-600 dark:text-indigo-400">
                          {m.value !== undefined ? `${Math.round(m.value * 100)}%` : '—'}
                        </div>
                      </div>
                    ))}
                  </div>

                  {/* Per-category detection + repair */}
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
                    <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
                      <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 mb-2">Detection by category</p>
                      <table className="w-full text-xs">
                        <thead>
                          <tr className="text-slate-400 text-left">
                            <th className="py-1 font-medium">Category</th>
                            <th className="py-1 font-medium text-right">Precision</th>
                            <th className="py-1 font-medium text-right">Recall</th>
                            <th className="py-1 font-medium text-right">F1</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                          {Object.entries(evalData.detection.by_category).map(([cat, m]) => (
                            <tr key={cat}>
                              <td className="py-1.5 font-medium capitalize">{cat.replace(/_/g, ' ')}</td>
                              <td className="py-1.5 text-right font-mono">{m.precision !== undefined ? `${Math.round(m.precision * 100)}%` : '—'}</td>
                              <td className="py-1.5 text-right font-mono">{m.recall !== undefined ? `${Math.round(m.recall * 100)}%` : '—'}</td>
                              <td className="py-1.5 text-right font-mono">{m.f1 !== undefined ? `${Math.round(m.f1 * 100)}%` : '—'}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>

                    <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
                      <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 mb-2">Repair accuracy by category</p>
                      <table className="w-full text-xs">
                        <thead>
                          <tr className="text-slate-400 text-left">
                            <th className="py-1 font-medium">Category</th>
                            <th className="py-1 font-medium text-right">Repaired</th>
                            <th className="py-1 font-medium text-right">Accuracy</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                          {Object.entries(evalData.repair.by_category).map(([cat, m]) => (
                            <tr key={cat}>
                              <td className="py-1.5 font-medium capitalize">{cat.replace(/_/g, ' ')}</td>
                              <td className="py-1.5 text-right font-mono">{m.repaired}/{m.injected}</td>
                              <td className="py-1.5 text-right font-mono">{Math.round(m.accuracy * 100)}%</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>

                  {/* Downstream model comparison */}
                  <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
                    <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 mb-1">Downstream model trained on dirty vs cleaned data</p>
                    <p className="text-[11px] text-slate-400 mb-3">{evalData.downstream.task} · 5-fold stratified CV</p>
                    <div className="space-y-2">
                      {Object.entries(evalData.downstream.models).map(([name, m]) => (
                        <div key={name} className="flex flex-wrap items-center gap-3 text-xs">
                          <span className="font-semibold w-40 capitalize">{name.replace(/_/g, ' ')}</span>
                          <span className="font-mono text-slate-500">dirty {Math.round(m.dirty_accuracy * 100)}%</span>
                          <ChevronRight className="h-3.5 w-3.5 text-slate-300" />
                          <span className="font-mono text-emerald-600 dark:text-emerald-400 font-semibold">cleaned {Math.round(m.cleaned_accuracy * 100)}%</span>
                          <span className="font-mono text-slate-400">(pristine {Math.round(m.pristine_accuracy * 100)}%)</span>
                          <span className={`px-1.5 py-0.5 rounded-md font-bold ${m.improvement >= 0 ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300' : 'bg-red-50 text-red-600 dark:bg-red-950/60 dark:text-red-300'}`}>
                            {m.improvement >= 0 ? '+' : ''}{Math.round(m.improvement * 1000) / 10}%
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Notes */}
                  <p className="text-[11px] text-slate-400 dark:text-slate-500 leading-relaxed">
                    Benchmark: {evalData.benchmark.rows}×{evalData.benchmark.columns} clean rows (seed {evalData.benchmark.seed}) with injected missing values, exact &amp; near duplicates, format drift and ±8σ outliers — ground truth known by construction.
                    Models: Isolation Forest, Local Outlier Factor, KNNImputer, thefuzz fuzzy matching.
                  </p>
                </div>
              )}
            </div>
          </div>
        )}

        {/* ── Step 2: Analyzing ── */}
        {step === 'analyze' && isProcessing && (
          <div className="max-w-md mx-auto text-center animate-in fade-in duration-300">
            <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-10 shadow-xl">
              <div className="relative w-20 h-20 mx-auto mb-6">
                <div className="absolute inset-0 rounded-full border-4 border-indigo-100 dark:border-indigo-950" />
                <div className="absolute inset-0 rounded-full border-4 border-transparent border-t-indigo-600 animate-spin" />
                <Brain className="absolute inset-0 m-auto h-8 w-8 text-indigo-600 animate-pulse" />
              </div>
              <h3 className="text-xl font-bold mb-2">Analyzing your data</h3>
              <p className="text-slate-500 dark:text-slate-400 text-sm mb-6">
                Profiling columns · Isolation Forest &amp; Local Outlier Factor · fuzzy duplicate matching…
              </p>
              <div className="h-1.5 bg-slate-100 dark:bg-slate-800 rounded-full overflow-hidden">
                <div className="h-full bg-gradient-to-r from-indigo-500 to-violet-500 rounded-full animate-pulse" style={{ width: '70%' }} />
              </div>
            </div>
          </div>
        )}

        {/* ── Step 3: Review ── */}
        {step === 'review' && result && (
          <div className="animate-in fade-in duration-300">
            <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 mb-6">
              <div>
                <h2 className="text-2xl font-bold tracking-tight">Review detected issues</h2>
                <p className="text-slate-500 dark:text-slate-400 text-sm mt-1">
                  {result.issuesFound} issues across {result.originalRows} rows · Approve, modify or reject each fix
                </p>
                <div className="flex flex-wrap items-center gap-2 mt-2">
                  <span className={`inline-flex items-center gap-1.5 px-2 py-1 rounded-md text-[11px] font-semibold border ${
                    explainStatus === 'done'
                      ? 'bg-indigo-50 text-indigo-700 border-indigo-200 dark:bg-indigo-950/50 dark:text-indigo-300 dark:border-indigo-900'
                      : explainStatus === 'loading'
                      ? 'bg-slate-50 text-slate-500 border-slate-200 dark:bg-slate-800/60 dark:text-slate-400 dark:border-slate-700'
                      : 'bg-slate-50 text-slate-400 border-slate-200 dark:bg-slate-800/60 dark:text-slate-500 dark:border-slate-700'
                  }`}>
                    {explainStatus === 'loading' && <Loader2 className="h-3 w-3 animate-spin" />}
                    {explainStatus === 'done' ? <Sparkles className="h-3 w-3" /> : <Brain className="h-3 w-3" />}
                    {explainStatus === 'loading' ? 'AI explanations loading…'
                      : explainStatus === 'done' ? 'AI explanations ready'
                      : explainStatus === 'unavailable' ? 'AI explanations unavailable'
                      : 'AI explanations'}
                  </span>
                  {profile && (
                    <button
                      onClick={() => setShowProfile(v => !v)}
                      className="inline-flex items-center gap-1.5 px-2 py-1 rounded-md text-[11px] font-semibold border bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/50 dark:text-emerald-300 dark:border-emerald-900 hover:opacity-80 transition-opacity"
                    >
                      <Database className="h-3 w-3" />
                      {showProfile ? 'Hide dataset profile' : 'Dataset profile'}
                    </button>
                  )}
                </div>
              </div>
              <button
                onClick={toggleSelectAllVisible}
                className="self-start sm:self-auto px-4 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-sm font-medium hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors"
              >
                {allVisibleSelected ? 'Deselect visible' : 'Select visible'}
              </button>
            </div>

            {/* Dataset profile — synopsis Objective 1 */}
            {showProfile && profile && (
              <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-4 mb-6 animate-in fade-in duration-200">
                <div className="flex flex-wrap items-center gap-x-5 gap-y-1 mb-4 text-xs text-slate-500 dark:text-slate-400">
                  <span><span className="font-bold text-slate-900 dark:text-white">{profile.rows}</span> rows</span>
                  <span><span className="font-bold text-slate-900 dark:text-white">{profile.columns}</span> columns</span>
                  <span><span className="font-bold text-slate-900 dark:text-white">{profile.missing_pct}%</span> cells missing</span>
                  <span><span className="font-bold text-slate-900 dark:text-white">{profile.duplicate_rows}</span> duplicate rows</span>
                  <span><span className="font-bold text-slate-900 dark:text-white">{profile.numeric_columns}</span> numeric · <span className="font-bold text-slate-900 dark:text-white">{profile.categorical_columns}</span> categorical</span>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                  {profile.column_profiles.map(col => (
                    <div key={col.name} className="rounded-lg border border-slate-100 dark:border-slate-800 p-3 bg-slate-50/60 dark:bg-slate-950/40">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-xs font-semibold truncate">{col.name}</span>
                        <span className="shrink-0 px-1.5 py-0.5 rounded text-[10px] font-bold uppercase tracking-wide bg-indigo-100 text-indigo-700 dark:bg-indigo-950/70 dark:text-indigo-300">
                          {col.inferred_type}
                        </span>
                      </div>
                      <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-1.5">
                        {col.missing_pct > 0 && (
                          <span className={col.missing_pct >= 10 ? 'text-red-500 font-semibold' : ''}>{col.missing_pct}% missing · </span>
                        )}
                        {col.unique} unique ({Math.round(col.cardinality * 100)}%)
                      </div>
                      {col.stats && (
                        <div className="text-[11px] text-slate-400 dark:text-slate-500 mt-1 font-mono truncate">
                          min {col.stats.min} · med {col.stats.median} · max {col.stats.max}
                        </div>
                      )}
                      {col.top_values && col.top_values.length > 0 && (
                        <div className="text-[11px] text-slate-400 dark:text-slate-500 mt-1 truncate" title={col.top_values.map(t => `${t.value} (${t.count})`).join(', ')}>
                          top: {col.top_values.slice(0, 3).map(t => `${t.value} (${t.count})`).join(', ')}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Stat cards */}
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-6">
              {[
                { label: 'Total Rows', value: result.originalRows, icon: Database, color: 'text-indigo-600 dark:text-indigo-400 bg-indigo-50 dark:bg-indigo-950/50' },
                { label: 'Issues Found', value: result.issuesFound, icon: AlertCircle, color: 'text-red-600 dark:text-red-400 bg-red-50 dark:bg-red-950/50' },
                { label: 'High Severity', value: severityCounts.high, icon: Shield, color: 'text-orange-600 dark:text-orange-400 bg-orange-50 dark:bg-orange-950/50' },
                { label: 'Selected', value: selected.size, icon: CheckCircle, color: 'text-emerald-600 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-950/50' },
              ].map(s => (
                <div key={s.label} className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-4">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-xs font-medium text-slate-500 dark:text-slate-400">{s.label}</span>
                    <span className={`w-8 h-8 rounded-lg flex items-center justify-center ${s.color}`}>
                      <s.icon className="h-4 w-4" />
                    </span>
                  </div>
                  <div className="text-2xl font-bold">{s.value}</div>
                </div>
              ))}
            </div>

            {/* Severity filters */}
            <div className="flex flex-wrap items-center gap-2 mb-4">
              <Filter className="h-4 w-4 text-slate-400 mr-1" />
              {(['all', 'high', 'medium', 'low'] as SeverityFilter[]).map(sev => {
                const count = sev === 'all' ? result.issuesFound : severityCounts[sev as keyof typeof severityCounts];
                const active = severityFilter === sev;
                return (
                  <button
                    key={sev}
                    onClick={() => setSeverityFilter(sev)}
                    className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition-all ${
                      active
                        ? 'bg-slate-900 text-white border-slate-900 dark:bg-white dark:text-slate-900 dark:border-white'
                        : 'bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:border-slate-300'
                    }`}
                  >
                    <span className={`inline-block w-1.5 h-1.5 rounded-full mr-1.5 ${sev === 'all' ? 'bg-slate-400' : SEVERITY_DOT[sev]}`} />
                    {sev === 'all' ? 'All' : sev.charAt(0).toUpperCase() + sev.slice(1)} ({count})
                  </button>
                );
              })}
            </div>

            {/* Issues table */}
            <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 overflow-hidden mb-6">
              <div className="overflow-x-auto max-h-[520px] overflow-y-auto">
                <table className="w-full text-sm">
                  <thead className="sticky top-0 bg-slate-50 dark:bg-slate-800/80 backdrop-blur z-10">
                    <tr className="border-b border-slate-200 dark:border-slate-700">
                      <th className="px-4 py-3 w-10">
                        <input
                          type="checkbox"
                          checked={allVisibleSelected}
                          onChange={toggleSelectAllVisible}
                          className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500 w-4 h-4"
                        />
                      </th>
                      {['Severity', 'Type', 'Column', 'Row', 'Description', 'Suggested Fix', 'Actions'].map(h => (
                        <th key={h} className="px-4 py-3 text-left font-semibold text-slate-500 dark:text-slate-400 text-xs uppercase tracking-wider">
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {filteredIssues.map(({ issue, idx }) => (
                      <Fragment key={idx}>
                        <tr
                          onClick={() => toggleIssue(idx)}
                          className={`cursor-pointer transition-colors ${
                            selected.has(idx)
                              ? 'bg-indigo-50/60 dark:bg-indigo-950/20 hover:bg-indigo-50 dark:hover:bg-indigo-950/30'
                              : 'hover:bg-slate-50 dark:hover:bg-slate-800/40'
                          }`}
                        >
                          <td className="px-4 py-3" onClick={e => e.stopPropagation()}>
                            <input
                              type="checkbox"
                              checked={selected.has(idx)}
                              onChange={() => toggleIssue(idx)}
                              className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500 w-4 h-4"
                            />
                          </td>
                          <td className="px-4 py-3">
                            <span className={`inline-flex items-center gap-1.5 px-2 py-1 rounded-md border text-[11px] font-bold uppercase tracking-wide ${SEVERITY_STYLES[issue.severity]}`}>
                              <span className={`w-1.5 h-1.5 rounded-full ${SEVERITY_DOT[issue.severity]}`} />
                              {issue.severity}
                            </span>
                          </td>
                          <td className="px-4 py-3 font-medium whitespace-nowrap">
                            {issue.type}
                            {issue.details?.detectors !== undefined && (
                              <span
                                className="ml-1.5 inline-flex items-center align-middle px-1 py-0.5 rounded bg-indigo-50 text-indigo-600 dark:bg-indigo-950/60 dark:text-indigo-300 text-[9px] font-bold uppercase tracking-wide"
                                title={`Detected by ${(issue.details.detectors as string[]).join(' + ')}`}
                              >
                                ML
                              </span>
                            )}
                          </td>
                          <td className="px-4 py-3 font-mono text-xs text-slate-500 dark:text-slate-400">{issue.column}</td>
                          <td className="px-4 py-3 text-slate-500 dark:text-slate-400">{issue.row ?? '—'}</td>
                          <td className="px-4 py-3 text-slate-600 dark:text-slate-300 max-w-[200px] truncate" title={issue.description}>
                            {issue.description}
                          </td>
                          <td className="px-4 py-3 max-w-[240px]">
                            <div className="truncate text-slate-500 dark:text-slate-400" title={issue.suggestion}>
                              {issue.suggestion}
                            </div>
                            {explanations[idx] && (
                              <div
                                className="mt-1 text-[11px] leading-snug text-indigo-600 dark:text-indigo-300 line-clamp-3"
                                title={explanations[idx]}
                              >
                                <Sparkles className="h-2.5 w-2.5 inline mr-0.5 -mt-0.5" />
                                {explanations[idx]}
                              </div>
                            )}
                          </td>
                          <td className="px-4 py-3" onClick={e => e.stopPropagation()}>
                            {issue.row != null && issue.type !== 'Duplicate' && (
                              <button
                                onClick={() => startEdit(idx)}
                                className="inline-flex items-center gap-1 px-2 py-1 rounded-md border border-slate-200 dark:border-slate-700 text-[11px] font-semibold text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                                title="Override the suggested value (human-in-the-loop)"
                              >
                                {overrides[idx] !== undefined ? 'Editing…' : 'Modify'}
                              </button>
                            )}
                            {overrides[idx] !== undefined && (
                              <div className="mt-1 text-[10px] font-mono text-emerald-600 dark:text-emerald-400 truncate max-w-[120px]" title={overrides[idx]}>
                                → {overrides[idx]}
                              </div>
                            )}
                          </td>
                        </tr>
                        {editingIdx === idx && (
                          <tr className="bg-indigo-50/70 dark:bg-indigo-950/30">
                            <td colSpan={8} className="px-4 py-3">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="text-xs font-semibold text-slate-700 dark:text-slate-200">
                                  Set <span className="font-mono">{issue.column}</span>
                                  {issue.row != null && <>[{issue.row}]</>} to:
                                </span>
                                <input
                                  autoFocus
                                  value={editValue}
                                  onChange={e => setEditValue(e.target.value)}
                                  onKeyDown={e => {
                                    if (e.key === 'Enter') saveEdit();
                                    if (e.key === 'Escape') setEditingIdx(null);
                                  }}
                                  placeholder={issue.suggestion}
                                  className="flex-1 min-w-[200px] px-3 py-1.5 rounded-lg border border-indigo-200 dark:border-indigo-800 bg-white dark:bg-slate-900 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-indigo-500"
                                />
                                <button
                                  onClick={saveEdit}
                                  className="px-3 py-1.5 rounded-lg bg-indigo-600 text-white text-xs font-semibold hover:bg-indigo-700 transition-colors"
                                >
                                  Save
                                </button>
                                <button
                                  onClick={() => setEditingIdx(null)}
                                  className="px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                                >
                                  Cancel
                                </button>
                                <span className="text-[11px] text-slate-500 dark:text-slate-400">
                                  Enter to save · Esc to cancel
                                </span>
                              </div>
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    ))}
                    {filteredIssues.length === 0 && (
                      <tr>
                        <td colSpan={8} className="px-4 py-10 text-center text-slate-400">
                          No {severityFilter !== 'all' && `${severityFilter} `}issues found
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Preview */}
            {result.preview.length > 0 && (
              <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 overflow-hidden mb-6">
                <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 flex items-center gap-2">
                  <FileSpreadsheet className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                  <h3 className="font-semibold text-sm">Data preview</h3>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead className="bg-slate-50 dark:bg-slate-800/50">
                      <tr>
                        {Object.keys(result.preview[0] || {}).map(key => (
                          <th key={key} className="px-3 py-2 text-left font-semibold text-slate-500 dark:text-slate-400 whitespace-nowrap">
                            {key}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                      {result.preview.slice(0, 5).map((row, i) => (
                        <tr key={i} className="hover:bg-slate-50 dark:hover:bg-slate-800/30">
                          {Object.values(row).map((v, j) => (
                            <td key={j} className="px-3 py-2 whitespace-nowrap text-slate-600 dark:text-slate-300 max-w-[160px] truncate">
                              {String(v) || <span className="text-slate-300 dark:text-slate-600 italic">empty</span>}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {/* Action bar */}
            <div className="sticky bottom-4 flex items-center justify-between gap-4 p-4 bg-white/90 dark:bg-slate-900/90 backdrop-blur-xl rounded-xl border border-slate-200 dark:border-slate-700 shadow-xl shadow-slate-900/5">
              <div className="text-sm text-slate-500 dark:text-slate-400">
                <span className="font-semibold text-slate-900 dark:text-white">{selected.size}</span> of {result.issuesFound} selected
              </div>
              <button
                onClick={handleClean}
                disabled={selected.size === 0 || isProcessing}
                className="px-6 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:bg-slate-200 disabled:text-slate-400 dark:disabled:bg-slate-800 text-white font-semibold shadow-lg shadow-indigo-500/25 disabled:shadow-none transition-all active:scale-[0.98] flex items-center gap-2"
              >
                {isProcessing ? (
                  <><Loader2 className="h-4 w-4 animate-spin" /> Cleaning…</>
                ) : (
                  <><Zap className="h-4 w-4" /> Clean {selected.size} Issues</>
                )}
              </button>
            </div>
          </div>
        )}

        {/* ── Step 4: Results ── */}
        {step === 'results' && result && (
          <div className="max-w-xl mx-auto text-center animate-in fade-in zoom-in duration-300">
            <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-8 sm:p-10 shadow-xl">
              <div className="w-16 h-16 rounded-full bg-emerald-100 dark:bg-emerald-950 flex items-center justify-center mx-auto mb-6">
                <CheckCircle className="h-8 w-8 text-emerald-600 dark:text-emerald-400" />
              </div>
              <h2 className="text-2xl font-bold mb-1">Cleaning complete!</h2>
              <p className="text-slate-500 dark:text-slate-400 text-sm mb-8">
                Your data has been processed successfully
              </p>

              <div className="grid grid-cols-2 gap-3 mb-8">
                {[
                  { label: 'Original Rows', value: result.originalRows, cls: 'text-slate-900 dark:text-white' },
                  { label: 'Cleaned Rows', value: result.cleanedRows, cls: 'text-emerald-600 dark:text-emerald-400' },
                  { label: 'Issues Fixed', value: result.issuesFixed, cls: 'text-indigo-600 dark:text-indigo-400' },
                  { label: 'Remaining', value: result.issuesFound - result.issuesFixed, cls: 'text-amber-600 dark:text-amber-400' },
                ].map(s => (
                  <div key={s.label} className="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-100 dark:border-slate-800">
                    <div className="text-xs font-medium text-slate-500 dark:text-slate-400 mb-1">{s.label}</div>
                    <div className={`text-2xl font-bold ${s.cls}`}>{s.value}</div>
                  </div>
                ))}
              </div>

              <div className="flex flex-col sm:flex-row gap-3">
                <button
                  onClick={handleDownload}
                  className="flex-1 py-3 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-semibold shadow-lg shadow-indigo-500/25 transition-all active:scale-[0.99] flex items-center justify-center gap-2"
                >
                  <Download className="h-5 w-5" /> Download CSV
                </button>
                <button
                  onClick={reset}
                  className="flex-1 py-3 rounded-xl border border-slate-200 dark:border-slate-700 font-semibold hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors"
                >
                  Clean Another
                </button>
              </div>
            </div>
          </div>
        )}
      </main>

      {/* Footer */}
      <footer className="border-t border-slate-200 dark:border-slate-800 py-6 mt-8">
        <p className="text-center text-xs text-slate-400 dark:text-slate-500">
          AI Data Cleaning Assistant · Next.js + FastAPI · Deployed on Vercel
        </p>
      </footer>
    </div>
  );
}