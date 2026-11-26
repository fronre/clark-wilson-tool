import { createContext, useContext, type ReactNode } from "react";

/**
 * Factory for dependency-injection contexts: one Provider + one hook per service,
 * with a clear error when the provider is missing.
 */
export function createServiceContext<T>(name: string) {
  const Context = createContext<T | null>(null);

  function Provider({ service, children }: { readonly service: T; readonly children: ReactNode }) {
    return <Context.Provider value={service}>{children}</Context.Provider>;
  }

  function useService(): T {
    const service = useContext(Context);
    if (service === null) {
      throw new Error(`use${name} must be used inside <${name}Provider>.`);
    }
    return service;
  }

  return [Provider, useService] as const;
}
