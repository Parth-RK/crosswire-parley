import { Component, type ErrorInfo, type ReactNode } from "react";
import { RotateCcw, ShieldAlert } from "lucide-react";

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends Component<
  ErrorBoundaryProps,
  ErrorBoundaryState
> {
  state: ErrorBoundaryState = { hasError: false, message: "" };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return {
      hasError: true,
      message: error.message || "Unexpected interface error.",
    };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("UI ErrorBoundary caught error:", error, info.componentStack);
  }

  render() {
    if (!this.state.hasError) return this.props.children;

    return (
      <div className="flex min-h-screen items-center justify-center bg-noir-950 p-6 text-noir-200">
        <div
          role="alert"
          className="w-full max-w-lg border border-alert/60 bg-noir-900 px-6 py-6 font-mono"
        >
          <div className="flex items-center gap-2 text-xs uppercase tracking-[0.2em] text-alert">
            <ShieldAlert className="h-4 w-4 shrink-0" />
            Terminal Fault
          </div>
          <p className="mt-3 text-sm leading-relaxed text-noir-200">
            The interface hit an unexpected error and paused rendering to protect
            session state.
          </p>
          <p className="mt-2 border border-noir-700 bg-noir-950 px-3 py-2 text-xs text-alert">
            {this.state.message}
          </p>
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="mt-4 inline-flex items-center gap-2 border border-crt/60 bg-crt/10 px-4 py-2 text-[11px] uppercase tracking-[0.18em] text-crt transition hover:bg-crt/20"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Reload terminal
          </button>
        </div>
      </div>
    );
  }
}
