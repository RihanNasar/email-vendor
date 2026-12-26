import { Component, type ReactNode } from "react";
import { Button, Empty } from "@/ui";

/** Keeps one broken page from taking the whole app down, and recovers from a deploy that replaced our files. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };
  static getDerivedStateFromError = (error: Error) => ({ error });

  render() {
    if (!this.state.error) return this.props.children;
    const stale = /dynamically imported module|module script/i.test(this.state.error.message);
    return (
      <Empty title={stale ? "There is a new version" : "This page stopped working"} action={<Button variant="primary" onClick={() => location.reload()}>Reload</Button>}>
        {stale ? "Reload to get it." : "Reload to try again. Your saved work is safe."}
      </Empty>
    );
  }
}
