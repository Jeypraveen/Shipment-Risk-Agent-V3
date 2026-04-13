import { AlertTriangle, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";

interface Props {
  error: any;
  onRetry?: () => void;
}

export default function ErrorBanner({ error, onRetry }: Props) {
  const status = error?.status;
  const message = error?.message || "An error occurred";
  const suggestion = error?.detail?.suggestion;

  return (
    <div className="bg-destructive/10 border border-destructive/30 rounded-lg p-4 flex items-start gap-3">
      <AlertTriangle className="h-5 w-5 text-destructive flex-shrink-0 mt-0.5" />
      <div className="flex-1 min-w-0">
        {status && <div className="text-xs font-mono text-destructive mb-1">HTTP {status}</div>}
        <p className="text-sm text-foreground">{message}</p>
        {suggestion && <p className="text-xs text-muted-foreground mt-1">{suggestion}</p>}
      </div>
      {onRetry && (
        <Button size="sm" variant="outline" onClick={onRetry}>
          <RefreshCw className="h-3.5 w-3.5 mr-1" /> Retry
        </Button>
      )}
    </div>
  );
}
