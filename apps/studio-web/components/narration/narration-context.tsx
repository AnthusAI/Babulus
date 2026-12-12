"use client";

import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { fetchAuthSession } from "aws-amplify/auth";
import { configureAmplify } from "@/lib/amplify-config";
import { fetchStudioSession } from "@/lib/studio-session";
import { createNarrationApi, type NarrationApi } from "@/lib/narration/api";
import { isOperatorGroups } from "@/lib/narration/access";

configureAmplify();

export type NarrationContextValue = {
  /** The organization (Prospectus Account) the person is working in. */
  orgId: string;
  orgName: string;
  isOperator: boolean;
  api: NarrationApi;
  /** The narration API address, written into embed snippets. */
  apiUrl: string;
};

const NarrationContext = createContext<NarrationContextValue | null>(null);

export function useNarration(): NarrationContextValue {
  const value = useContext(NarrationContext);
  if (!value) throw new Error("useNarration must be used inside the Narration area");
  return value;
}

async function accessToken(): Promise<string | null> {
  const session = await fetchAuthSession();
  return session.tokens?.accessToken?.toString() ?? null;
}

type State =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; orgId: string; orgName: string; isOperator: boolean };

/** Works out who is signed in and which organization they are working in, then offers the narration API to the area. */
export function NarrationProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<State>({ kind: "loading" });
  const apiUrl = (process.env.NEXT_PUBLIC_BABULUS_API_ENDPOINT ?? "").replace(/\/+$/, "");
  const api = useMemo(() => createNarrationApi({ baseUrl: apiUrl, getToken: accessToken }), [apiUrl]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [studio, auth] = await Promise.all([fetchStudioSession(), fetchAuthSession()]);
        const orgId = studio.selectedAccountId;
        if (!studio.signedIn || !orgId) throw new Error("No organization is selected.");
        const groups = auth.tokens?.accessToken?.payload?.["cognito:groups"];
        const groupNames = Array.isArray(groups) ? groups.filter((group): group is string => typeof group === "string") : [];
        const orgName = studio.accounts?.find((account) => account.accountId === orgId)?.accountName ?? "Your organization";
        if (!cancelled) setState({ kind: "ready", orgId, orgName, isOperator: isOperatorGroups(groupNames) });
      } catch (error) {
        if (!cancelled) setState({ kind: "error", message: error instanceof Error ? error.message : "Could not load your session." });
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  if (state.kind === "loading") {
    return <p className="p-6 text-sm text-muted-foreground">Loading narration...</p>;
  }
  if (state.kind === "error") {
    return (
      <p role="alert" className="p-6 text-sm text-destructive">
        {state.message}
      </p>
    );
  }
  return (
    <NarrationContext.Provider
      value={{ orgId: state.orgId, orgName: state.orgName, isOperator: state.isOperator, api, apiUrl }}
    >
      {children}
    </NarrationContext.Provider>
  );
}
