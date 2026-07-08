import { Component, type ErrorInfo, type ReactNode } from "react";
import { Button, Notice } from "@/components/ui/primitives";

interface State {
  error: Error | null;
}

/** Keeps one broken page from taking the whole console down; reset by navigating away. */
export class RouteBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("Route crashed", error, info.componentStack);
  }

  render(): ReactNode {
    if (!this.state.error) return this.props.children;
    return (
      <div className="mx-auto max-w-md space-y-3 py-16">
        <Notice tone="danger" title="This page failed to render">
          {this.state.error.message}
        </Notice>
        <Button variant="outline" onClick={() => this.setState({ error: null })}>
          Try again
        </Button>
      </div>
    );
  }
}
