import { ExternalLink, KeyRound } from "lucide-react";
import { useState } from "react";

import { api } from "../api/client";
import type { ContentStage, RolloutDetail } from "../api/types";
import { useCan } from "../auth/AuthContext";
import { formatDateTime, timeSince } from "../lib/format";
import { errorMessage } from "../lib/useApi";
import { ContentStageStepper } from "./ContentStage";
import { Button, Card, ErrorBanner } from "./ui";

/** One environment the course was pushed to: its link and logins revealed on request. */
function Environment({
  title,
  url,
  pushedAt,
  hasAccess,
  canReveal,
  accessPath,
  restrictedHint,
}: {
  title: string;
  url: string;
  pushedAt: string | null;
  hasAccess: boolean | null;
  canReveal: boolean | null;
  accessPath: string;
  restrictedHint: string;
}) {
  const [access, setAccess] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const reveal = async () => {
    setBusy(true);
    setError(null);
    try {
      const data = await api.get<Record<string, string>>(accessPath);
      setAccess(Object.values(data)[0] ?? "");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-1.5 border-t border-gray-100 pt-3">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-xs font-medium uppercase tracking-wide text-gray-500">{title}</span>
        {pushedAt && <span className="text-xs text-gray-400">{formatDateTime(pushedAt)}</span>}
      </div>
      <ErrorBanner message={error} />
      <a href={url} target="_blank" rel="noreferrer noopener" className="flex items-center gap-1 break-all text-blue-600 hover:underline">
        {url} <ExternalLink className="size-3.5 shrink-0" />
      </a>
      {access !== null ? (
        <pre className="whitespace-pre-wrap break-words rounded-md bg-gray-50 px-3 py-2 font-mono text-xs text-gray-800">{access}</pre>
      ) : canReveal ? (
        <Button variant="secondary" busy={busy} onClick={() => void reveal()}>
          <KeyRound className="size-4" /> Show logins
        </Button>
      ) : (
        hasAccess && <p className="text-xs text-gray-500">{restrictedHint}</p>
      )}
    </div>
  );
}

function BetaEnvironment({ rollout }: { rollout: RolloutDetail }) {
  if (!rollout.beta_url) return null;
  return (
    <Environment
      title="Beta"
      url={rollout.beta_url}
      pushedAt={rollout.ready_for_testing_at}
      hasAccess={rollout.has_beta_access}
      canReveal={rollout.can_reveal_beta_access}
      accessPath={`/rollouts/${rollout.id}/beta-access/`}
      restrictedHint="Beta logins are visible only to the coordinator and the content team."
    />
  );
}

function ProductionEnvironment({ rollout }: { rollout: RolloutDetail }) {
  if (!rollout.prod_url || (rollout.status !== "production_check" && rollout.status !== "live")) return null;
  return (
    <Environment
      title="Production"
      url={rollout.prod_url}
      pushedAt={rollout.pushed_to_prod_at}
      hasAccess={rollout.has_prod_access}
      canReveal={rollout.can_reveal_prod_access}
      accessPath={`/rollouts/${rollout.id}/prod-access/`}
      restrictedHint="Logins are shared once the course is live."
    />
  );
}

/** Internal view of the content phase: who has it, what they're doing, and the beta and production to test. */
export function ContentPanel({ rollout, onChanged }: { rollout: RolloutDetail; onChanged: () => Promise<void> }) {
  const can = useCan();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!rollout.content_team) return null;
  const canUpdateStage = can("prepare_content") && rollout.status === "with_content_team";

  const updateStage = async (stage: ContentStage, note: string) => {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/rollouts/${rollout.id}/content-stage/`, { stage, note });
      await onChanged();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title="Content team">
      <div className="space-y-3 text-sm">
        <ErrorBanner message={error} />
        <div>
          <div className="font-medium text-gray-900">{rollout.content_team.name}</div>
          <div className="text-xs text-gray-500">
            Handed over {formatDateTime(rollout.handed_to_content_at)}
            {rollout.status === "with_content_team" && ` · with them for ${timeSince(rollout.status_changed_at)}`}
          </div>
        </div>
        {rollout.status === "with_content_team" && <ContentStageStepper rollout={rollout} editable={canUpdateStage} busy={busy} onSubmit={updateStage} />}
        <BetaEnvironment rollout={rollout} />
        <ProductionEnvironment rollout={rollout} />
      </div>
    </Card>
  );
}

/** The university's view of the content phase: the stage, the beta once CSI shares it, and production once live. */
export function CourseProgressPanel({ rollout }: { rollout: RolloutDetail }) {
  if (!rollout.handed_to_content_at) return null;
  const live = rollout.status === "live";
  return (
    <Card title={live ? "Your live course" : "Course preparation"}>
      <div className="space-y-3 text-sm">
        {!live && (
          <div className="text-xs text-gray-500">
            CSI started preparing it {formatDateTime(rollout.handed_to_content_at)}. You'll be notified at each step.
          </div>
        )}
        {rollout.status === "with_content_team" && <ContentStageStepper rollout={rollout} editable={false} busy={false} onSubmit={async () => {}} />}
        {!live && <BetaEnvironment rollout={rollout} />}
        <ProductionEnvironment rollout={rollout} />
      </div>
    </Card>
  );
}
