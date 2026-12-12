/**
 * Who sees what in the Narration area. The Studio's Cognito groups decide: the `operators` group is an administrator's
 * decision, and Account ids are the organizations a person belongs to. The API checks the same groups on every call,
 * so hiding a screen here is a courtesy, never the protection.
 */
export const OPERATORS_GROUP = "operators";

export type NarrationNavItem = { label: string; href: string };

export function isOperatorGroups(groups: readonly string[]): boolean {
  return groups.includes(OPERATORS_GROUP);
}

/** The Narration area's navigation. Operations is listed only for operators. */
export function narrationNavigation(isOperator: boolean): NarrationNavItem[] {
  const items: NarrationNavItem[] = [{ label: "Sites", href: "/narration" }];
  if (isOperator) items.push({ label: "Operations", href: "/narration/operations" });
  return items;
}

/** Whether the cloud generation switch may be changed by this person. Members see it but cannot change it. */
export function canChangeCloudSwitch(isOperator: boolean): boolean {
  return isOperator;
}
