"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Database,
  Lock,
  PlugZap,
  Save,
  ScanText,
  Trash2,
} from "lucide-react";
import { AccessBanner } from "@/components/AccessBanner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

interface SettingsState {
  ai_provider: "auto" | "ollama" | "rule_based" | "openai_compatible";
  ollama_base_url: string;
  ollama_model: string;
  openai_base_url: string;
  openai_model: string;
  openai_consent_granted: boolean;
  openai_api_key_configured: boolean;
  linkedin_api_configured: boolean;
  linkedin_api_status: string;
  enable_tesseract_ocr: boolean;
  ollama_reachable: boolean;
}

export default function SettingsPage() {
  const [settings, setSettings] = useState<SettingsState | null>(null);
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  const [confirmDeleteText, setConfirmDeleteText] = useState("");
  const [deletingAll, setDeletingAll] = useState(false);
  const [deletedMsg, setDeletedMsg] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/settings")
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (data) setSettings(data);
      })
      .catch(() => {});
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!settings) return;
    setSaving(true);
    setSavedMsg(null);
    try {
      const res = await fetch("/api/settings", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ai_provider: settings.ai_provider,
          ollama_base_url: settings.ollama_base_url,
          ollama_model: settings.ollama_model,
          openai_base_url: settings.openai_base_url,
          openai_model: settings.openai_model,
          openai_consent_granted: settings.openai_consent_granted,
        }),
      });
      if (res.ok) {
        setSettings(await res.json());
        setSavedMsg("Settings saved.");
      }
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteAllStoredData = async () => {
    if (confirmDeleteText.trim() !== "DELETE") return;
    setDeletingAll(true);
    setDeletedMsg(null);
    try {
      const res = await fetch("/api/records", { method: "DELETE" });
      if (res.ok) {
        setConfirmDeleteText("");
        setDeletedMsg("All stored posts, employers, recruitment partners, and source logs have been deleted.");
      }
    } finally {
      setDeletingAll(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-[#1F1B2E]">
          Settings
        </h1>
        <p className="mt-1 text-sm text-[#6B6880]">
          Configure local AI extraction, review non-local consent warnings, and manage stored data.
        </p>
      </div>

      <AccessBanner
        tone="success"
        title="Local only — Zero LinkedIn Credentials or Cookies"
        message="LeadFlow runs locally on your machine with SQLite. There is intentionally NO place to enter LinkedIn passwords, session cookies, or OTPs anywhere in this application. API secrets are read exclusively from environment variables."
      />

      {settings && (
        <Card>
          <CardHeader className="border-b border-[#ECE9F3]">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Cpu className="h-4 w-4 text-[#7C5CFF]" aria-hidden="true" />
                <h2 className="text-sm font-semibold text-[#1F1B2E]">
                  AI Extraction Provider
                </h2>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone={settings.ollama_reachable ? "mint" : "peach"}>
                  Ollama reachable: {settings.ollama_reachable ? "Yes" : "No"}
                </Badge>
                <Badge tone="lavender">
                  Model: {settings.ollama_model}
                </Badge>
              </div>
            </div>
          </CardHeader>

          <CardContent className="pt-5">
            <form onSubmit={handleSave} className="space-y-4 text-xs">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block font-medium text-[#1F1B2E]">
                    Provider Mode
                  </label>
                  <select
                    value={settings.ai_provider}
                    onChange={(e) =>
                      setSettings({
                        ...settings,
                        ai_provider: e.target.value as SettingsState["ai_provider"],
                      })
                    }
                    className="w-full h-10 rounded-xl border border-[#ECE9F3] bg-[#FFFFFF] px-3 text-xs text-[#1F1B2E] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#7C5CFF]"
                  >
                    <option value="auto">
                      Auto (Ollama default, Rule-based fallback)
                    </option>
                    <option value="ollama">Ollama (Local LLM)</option>
                    <option value="rule_based">Rule-based only</option>
                    <option value="openai_compatible">
                      OpenAI-compatible (non-local, requires consent)
                    </option>
                  </select>
                </div>

                <div>
                  <label className="mb-1 block font-medium text-[#1F1B2E]">
                    Ollama Model Name
                  </label>
                  <Input
                    value={settings.ollama_model}
                    onChange={(e) =>
                      setSettings({ ...settings, ollama_model: e.target.value })
                    }
                    className="font-mono text-xs"
                  />
                </div>

                <div>
                  <label className="mb-1 block font-medium text-[#1F1B2E]">
                    Ollama Base URL
                  </label>
                  <Input
                    value={settings.ollama_base_url}
                    onChange={(e) =>
                      setSettings({ ...settings, ollama_base_url: e.target.value })
                    }
                    className="font-mono text-xs"
                  />
                </div>

                <div>
                  <label className="mb-1 block font-medium text-[#1F1B2E]">
                    OpenAI-Compatible Model
                  </label>
                  <Input
                    value={settings.openai_model}
                    onChange={(e) =>
                      setSettings({ ...settings, openai_model: e.target.value })
                    }
                    className="font-mono text-xs"
                  />
                </div>
              </div>

              <div className="rounded-2xl border border-[#F8CBB6] bg-[#FFE8DC]/55 p-3.5 space-y-2">
                <div className="flex items-start gap-2 text-[#5C1F08]">
                  <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
                  <p className="font-medium">
                    Warning for non-local AI providers: enabling OpenAI-compatible mode sends pasted LinkedIn post and comment text to an external API endpoint. Keep this off if you want 100% local processing.
                  </p>
                </div>

                <label className="flex items-start gap-2.5 pt-1 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={settings.openai_consent_granted}
                    onChange={(e) =>
                      setSettings({
                        ...settings,
                        openai_consent_granted: e.target.checked,
                      })
                    }
                    className="mt-0.5 h-4 w-4 accent-[#7C5CFF]"
                  />
                  <span className="text-[#1F1B2E]">
                    I explicitly consent to sending post and comment text to the configured external OpenAI-compatible provider (requires{" "}
                    <code className="font-mono">OPENAI_API_KEY</code> in <code className="font-mono">.env</code>).
                  </span>
                </label>
              </div>

              {savedMsg && (
                <div className="flex items-center gap-1.5 text-[#145A38] font-medium">
                  <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                  {savedMsg}
                </div>
              )}

              <Button type="submit" disabled={saving}>
                <Save className="h-3.5 w-3.5" aria-hidden="true" />
                {saving ? "Saving..." : "Save Settings"}
              </Button>
            </form>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader className="border-b border-[#ECE9F3]">
          <div className="flex items-center gap-2">
            <PlugZap className="h-4 w-4 text-[#7C5CFF]" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-[#1F1B2E]">
              Content Providers Status
            </h2>
          </div>
        </CardHeader>
        <CardContent className="pt-4 space-y-3 text-xs">
          <div className="flex items-center justify-between rounded-xl border border-[#ECE9F3] bg-[#FAFAF7] px-4 py-3">
            <div>
              <p className="font-semibold text-[#1F1B2E]">
                Official LinkedIn API Provider
              </p>
              <p className="mt-0.5 text-[#6B6880]">
                Stub provider; unofficial endpoints, scraping, or credential/cookie collection are never implemented.
              </p>
            </div>
            <Badge tone="peach">
              {settings?.linkedin_api_status || "Not connected / untested"}
            </Badge>
          </div>

          <div className="flex items-center justify-between rounded-xl border border-[#ECE9F3] bg-[#FAFAF7] px-4 py-3">
            <div className="flex items-center gap-2">
              <ScanText className="h-4 w-4 text-[#7C5CFF]" aria-hidden="true" />
              <div>
                <p className="font-semibold text-[#1F1B2E]">
                  Screenshot OCR (Tesseract)
                </p>
                <p className="mt-0.5 text-[#6B6880]">
                  Controlled via <span className="font-mono">ENABLE_TESSERACT_OCR</span>; always requires manual review.
                </p>
              </div>
            </div>
            <Badge tone={settings?.enable_tesseract_ocr ? "mint" : "neutral"}>
              {settings?.enable_tesseract_ocr ? "Enabled" : "Disabled"}
            </Badge>
          </div>

          <div className="flex items-center justify-between rounded-xl border border-[#ECE9F3] bg-[#FAFAF7] px-4 py-3">
            <div className="flex items-center gap-2">
              <Lock className="h-4 w-4 text-[#7C5CFF]" aria-hidden="true" />
              <div>
                <p className="font-semibold text-[#1F1B2E]">
                  External API Key
                </p>
                <p className="mt-0.5 text-[#6B6880]">
                  Loaded only from <code className="font-mono">OPENAI_API_KEY</code> env var.
                </p>
              </div>
            </div>
            <Badge tone={settings?.openai_api_key_configured ? "mint" : "neutral"}>
              {settings?.openai_api_key_configured ? "Configured" : "Not set"}
            </Badge>
          </div>
        </CardContent>
      </Card>

      <Card className="border-[#F8CBB6]">
        <CardHeader className="border-b border-[#ECE9F3]">
          <div className="flex items-center gap-2">
            <Database className="h-4 w-4 text-[#8F3412]" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-[#1F1B2E]">
              Delete All Stored Data
            </h2>
          </div>
          <p className="text-xs text-[#6B6880]">
            Permanently deletes all analysed posts, employers, recruitment partners, contacts, and source logs from your local SQLite database.
          </p>
        </CardHeader>
        <CardContent className="pt-4 space-y-3 text-xs">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <div className="flex-1 max-w-xs">
              <label
                htmlFor="confirm-delete-input"
                className="mb-1 block font-medium text-[#1F1B2E]"
              >
                Type <code className="font-mono font-bold">DELETE</code> to confirm
              </label>
              <Input
                id="confirm-delete-input"
                value={confirmDeleteText}
                onChange={(e) => setConfirmDeleteText(e.target.value)}
                placeholder="DELETE"
                className="font-mono text-xs"
              />
            </div>

            <div className="sm:pt-5">
              <Button
                type="button"
                variant="danger"
                disabled={confirmDeleteText.trim() !== "DELETE" || deletingAll}
                onClick={handleDeleteAllStoredData}
              >
                <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                {deletingAll ? "Deleting..." : "Delete all stored data"}
              </Button>
            </div>
          </div>

          {deletedMsg && (
            <AccessBanner tone="success" message={deletedMsg} />
          )}
        </CardContent>
      </Card>
    </div>
  );
}
