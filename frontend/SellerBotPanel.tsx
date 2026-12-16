/**
 * Configuration chatbot vendeur — branchée sur
 * GET/PUT /api/messaging/shops/:shopId/chat-config
 */
import React, { useEffect, useState } from "react";

type Config = {
  enabled: boolean;
  welcome_message: string;
  custom_instructions: string;
  context_json: string;
};

type Props = {
  shopId: string;
  shopName?: string;
  apiBase?: string;
  getToken: () => string | null;
};

const empty: Config = {
  enabled: true,
  welcome_message: "",
  custom_instructions: "",
  context_json: "",
};

export function SellerBotPanel({
  shopId,
  shopName,
  apiBase = "/api/messaging",
  getToken,
}: Props) {
  const [cfg, setCfg] = useState<Config>(empty);
  const [status, setStatus] = useState<"idle" | "loading" | "saving" | "saved" | "error">(
    "loading"
  );
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancel = false;
    (async () => {
      try {
        const res = await fetch(
          `${apiBase}/shops/${encodeURIComponent(shopId)}/chat-config`,
          { headers: { Authorization: `Bearer ${getToken() || ""}` } }
        );
        if (res.status === 404 || res.status === 204) {
          if (!cancel) setStatus("idle");
          return;
        }
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        if (!cancel && data) {
          setCfg({
            enabled: Boolean(data.enabled),
            welcome_message: data.welcome_message || "",
            custom_instructions: data.custom_instructions || "",
            context_json: data.context_json || "",
          });
        }
        if (!cancel) setStatus("idle");
      } catch (e) {
        if (!cancel) {
          setError(e instanceof Error ? e.message : "Chargement impossible");
          setStatus("error");
        }
      }
    })();
    return () => {
      cancel = true;
    };
  }, [shopId, apiBase, getToken]);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setStatus("saving");
    setError(null);
    try {
      const res = await fetch(
        `${apiBase}/shops/${encodeURIComponent(shopId)}/chat-config`,
        {
          method: "PUT",
          headers: {
            Authorization: `Bearer ${getToken() || ""}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify(cfg),
        }
      );
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setStatus("saved");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Enregistrement impossible");
      setStatus("error");
    }
  }

  return (
    <form onSubmit={save} style={{ display: "grid", gap: 12, maxWidth: 560 }}>
      <h2 style={{ margin: 0 }}>
        Assistant boutique{shopName ? ` — ${shopName}` : ""}
      </h2>
      <label>
        <input
          type="checkbox"
          checked={cfg.enabled}
          onChange={(e) => setCfg({ ...cfg, enabled: e.target.checked })}
        />{" "}
        Chatbot activé
      </label>
      <label>
        Message d&apos;accueil
        <textarea
          value={cfg.welcome_message}
          onChange={(e) => setCfg({ ...cfg, welcome_message: e.target.value })}
          rows={3}
        />
      </label>
      <label>
        Instructions personnalisées
        <textarea
          value={cfg.custom_instructions}
          onChange={(e) => setCfg({ ...cfg, custom_instructions: e.target.value })}
          rows={4}
        />
      </label>
      <label>
        Infos boutique (horaires, livraison, services) — JSON ou texte
        <textarea
          value={cfg.context_json}
          onChange={(e) => setCfg({ ...cfg, context_json: e.target.value })}
          rows={4}
        />
      </label>
      <p style={{ margin: 0, fontSize: 13 }}>
        Le passage en prise en charge humaine se fait dans la conversation (mode humain).
        Les réponses automatiques s&apos;arrêtent tant que le mode n&apos;est pas remis sur
        auto.
      </p>
      <button type="submit" disabled={status === "saving" || status === "loading"}>
        {status === "saving" ? "Enregistrement…" : "Enregistrer"}
      </button>
      {status === "saved" && (
        <p>Paramètres pris en compte par le moteur de réponse.</p>
      )}
      {error && <p role="alert">{error}</p>}
    </form>
  );
}
