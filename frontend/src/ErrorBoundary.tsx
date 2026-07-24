import React from "react";

type ErrorBoundaryState = {
  error: Error | null;
};

export default class ErrorBoundary extends React.Component<React.PropsWithChildren, ErrorBoundaryState> {
  state: ErrorBoundaryState = { error: null };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { error };
  }

  componentDidCatch(error: Error, info: React.ErrorInfo) {
    console.error("Frontend render error", error, info);
  }

  render() {
    if (!this.state.error) {
      return this.props.children;
    }

    return (
      <div className="app-error">
        <div>
          <div className="signal-brand"><i>◉</i> VECTOR / DAILY</div>
          <h1>The interface hit a snag.</h1>
          <p>{this.state.error.message || "A frontend error stopped this screen from rendering."}</p>
          <button onClick={() => window.location.reload()}>Reload app</button>
        </div>
      </div>
    );
  }
}
