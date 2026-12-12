import type { Stack } from "aws-cdk-lib";
import { Fn } from "aws-cdk-lib";
import { StringParameter } from "aws-cdk-lib/aws-ssm";
import { studioBranchSegment } from "../session-secret/naming.js";

/**
 * What the narration API (the control plane stack) needs to trust this pool's tokens, published as plain SSM parameters.
 * Nothing here is a secret: a pool id and app client ids appear in every sign-in URL and token.
 *
 * The control plane reads the production branch's parameters (`/babulus/studio/main/auth/...`) while it deploys, so only a
 * `main` build feeds the production API; other branches and the sandbox write parameters of their own.
 */
export const OPERATORS_GROUP = "operators";

export function authParameterName(kind: "user-pool-id" | "client-ids", environment: Record<string, string | undefined> = process.env): string {
  return `/babulus/studio/${studioBranchSegment(environment)}/auth/${kind}`;
}

export interface PublishedAuthIds {
  userPoolId: string;
  /** The app clients that may present tokens to the narration API (comma separated in the parameter). */
  clientIds: readonly string[];
}

/**
 * Writes the pool id and the allowed app client ids to SSM. The CLI (`babulus login`) signs in on the web app client, so
 * that one client id is both the browser's and the command's; the Prospectus server client is not listed because its
 * tokens never leave the Studio server.
 */
export function publishAuthParameters(authStack: Stack, ids: PublishedAuthIds, environment: Record<string, string | undefined> = process.env): void {
  if (ids.clientIds.length === 0) throw new Error("Publish at least one app client id for the narration API.");
  new StringParameter(authStack, "PublishedUserPoolId", {
    parameterName: authParameterName("user-pool-id", environment),
    description: "The Studio user pool the narration API accepts operator tokens from",
    stringValue: ids.userPoolId,
  });
  new StringParameter(authStack, "PublishedClientIds", {
    parameterName: authParameterName("client-ids", environment),
    description: "Comma separated app client ids whose access tokens the narration API accepts",
    stringValue: Fn.join(",", [...ids.clientIds]),
  });
}
