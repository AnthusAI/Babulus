# Setting up Babulus in a new AWS account

Normally a merge to `main` deploys everything that changes. This guide covers what that can't do: the stacks and
settings that must exist first, and the ones a person has to apply. Follow it in order.

**Who runs what:** every `aws` and script command here needs a person with an administrator session in the target
account. The pipeline deliberately can't run them. Agents should prepare the change and hand over the command; if a
permission check blocks an agent, it stops rather than working around the check.

All stacks are in `us-east-1`. The stack names below are what the existing account uses, and later steps look some of
them up by name.

| Order | What | Applied by | Depends on |
|---|---|---|---|
| 1 | Amplify app connected to `main` | Person | Nothing |
| 2 | `infra/github-deploy` | Person | Amplify app |
| 3 | First Studio build | Pipeline | Step 2 |
| 4 | `infra/studio-server-role` | Person | Step 3, Prospectus |
| 5 | `infra/babul-us-edge` | Person | Step 3, certificate |
| 6 | CDK bootstrap | Person | Nothing |
| 7 | Private settings | Person | Step 6 |
| 8 | Check the Studio published its sign-in | Person | Step 3 |
| 9 | `infra/control-plane-deploy` | Person | Steps 2, 3, 5, 6 |
| 10 | Control plane | Pipeline | Steps 7, 8, 9 |
| 11 | First sign-in | Person | Step 10 |
| 12 | Make yourself an operator | Person | Step 11 |

## 1. Connect the Amplify app

Create the Amplify app for this repository, on branch `main`, with build settings from `amplify.yml`. Do this once and
treat any later console reconnect as a reviewed change, because reconnecting has destroyed a backend before.

## 2. Let GitHub start builds: `infra/github-deploy`

This stack also creates the account's GitHub OIDC provider, which step 9 needs. An account can hold only one, so if it
already exists, remove that resource from the deploy or the stack will fail.

```bash
aws cloudformation deploy --profile <profile> --region us-east-1 --stack-name babulus-github-deploy \
  --template-file infra/github-deploy/template.yml --capabilities CAPABILITY_NAMED_IAM \
  --parameter-overrides AmplifyAppId=<app id> GitHubOwnerId=<owner id> GitHubRepoId=<repo id>
```

Get the two GitHub ids with `gh api repos/AnthusAI/Babulus --jq '.owner.id, .id'`. Set the repository variables
`AMPLIFY_APP_ID` and `AMPLIFY_DEPLOY_ROLE_ARN` (the `RoleArn` output).

## 3. Run the first Studio build

Merge to `main`, or rerun the Deploy job. The build creates the Studio's Cognito user pool (with its `operators` group)
and assets bucket, which the next steps need. It also publishes the pool's id and the app client ids that issue tokens as
SSM parameters under `/babulus/studio/main/auth/`, which the control plane reads when it deploys.

## 4. Give the Studio its server role: `infra/studio-server-role`

```bash
aws cloudformation deploy --profile <profile> --region us-east-1 --stack-name babulus-studio-server \
  --template-file infra/studio-server-role/template.yml --capabilities CAPABILITY_NAMED_IAM \
  --parameter-overrides ProspectusAccountsApiStageArn=<arn> UserPoolArn=<arn> AssetsBucketName=<name>
```

Then attach the `RoleArn` output as the Amplify app's compute role. Sign-in details are in
[google-sign-in.md](google-sign-in.md).

## 5. Create the front door: `infra/babul-us-edge`

The domain's DNS lives in another AWS account, and Amplify refuses to attach a domain across accounts, so CloudFront
serves it. Request and DNS-validate a certificate in `us-east-1` first.

```bash
aws cloudformation deploy --profile <profile> --region us-east-1 --stack-name babul-us-edge \
  --template-file infra/babul-us-edge/template.yml \
  --parameter-overrides CertificateArn=<arn> AmplifyAppId=<app id> CachePolicyId=<id> OriginRequestPolicyId=<id>
```

The two policy ids are the AWS-managed `CachingDisabled` and `AllViewerExceptHostHeader` policies. Point the domain at
the `DistributionDomainName` output. Keep the distribution's comment as `babul.us front door`, because step 9 finds it
by that comment.

## 6. Bootstrap CDK

```bash
npx cdk bootstrap aws://<account id>/us-east-1
```

The control plane uses only the assets bucket this creates. It never assumes the bootstrap roles, one of which has
full administrator access.

## 7. Write the private settings

Copy `infra/control-plane-deploy/deploy-context.example.json` to a file **outside the repository** and fill it in.
Dollar figures and email addresses never go in Git. [control-plane-deploy.md](control-plane-deploy.md) lists every
key.

```bash
AWS_PROFILE=<profile> infra/control-plane-deploy/write-deploy-context.sh --account <account id> --values <file>
```

The values end up in Parameter Store as a SecureString, which is the place to change them later.

## 8. Check the Studio published its sign-in

There is one sign-in: people use Google on the Studio's user pool, and the control plane accepts that pool's tokens. The
control plane owns no user pool and no Google client. Check that the first Studio build published what the control plane
reads:

```bash
aws ssm get-parameters-by-path --profile <profile> --region us-east-1 --path /babulus/studio/main/auth
```

It lists `user-pool-id` and `client-ids`. If it lists nothing, the Studio build on `main` has not run since this was
added; rerun it (step 3). The control plane deploy fails, changing nothing, while the parameters are missing.

## 9. Create the deploy roles: `infra/control-plane-deploy`

Review the permissions in the template first. Then:

```bash
AWS_PROFILE=<profile> infra/control-plane-deploy/bootstrap.sh --account <account id>
```

It stops and names the step to go back to if something is missing. It shows the change set and asks before applying
(`--plan-only` applies nothing), sets the repository variable `CONTROL_PLANE_DEPLOY_ROLE_ARN`, and checks that the
deployed template matches `main`. It is safe to rerun. Why this is by hand: the roles are what the pipeline deploys with, and it is denied
from changing them, so that merged code can't widen its own permissions.

## 10. Deploy the control plane

Run the "Control plane deploy" workflow from `main`, or merge a change under `packages/control-plane`. From here it
deploys on merge. Any permission the first run lacks shows up as an `AccessDenied` in the workflow log. Add it to the
template and repeat from the rerun steps below; new permissions need approval.

## 11. Sign in once

Sign in to the Studio at babul.us with Google. That creates your user in the Studio user pool, and the next step needs
it to exist. (The old operator console, [apps/console](../apps/console/README.md), signed in on the control plane's own
user pool, which no longer exists. It cannot sign in until it is moved into the Studio.)

## 12. Make yourself an operator

An operator token is accepted only for a user in the Studio user pool's `operators` group. Anyone with a Google
account can sign in to that pool, so membership is what makes an operator, and only a person with an administrator
session can grant it. The Studio's Amplify backend creates the group empty, so nobody is an operator by default.

```bash
AWS_PROFILE=<profile> infra/control-plane-deploy/add-operator.sh --account <account id> --email <their address>
```

It reads the pool id from `/babulus/studio/main/auth/user-pool-id`, finds the user by email and adds them to the group.
If the Studio has not published its pool, or nobody has signed in with that address yet, it says so and stops. Add
`--remove` to take the role away; their existing tokens stop working when they expire, within an hour. After being
added, a person signs in again (`babulus login` for a local worker) to get a token that carries the group.

An operator then turns the cloud fallback on for each site (today with `PATCH /sites/{id}`; the Studio's narration area will
add a page for it), by entering the
Prospectus Account UUID that pays for it. Until then no site can use the cloud.

## What must be rerun by hand later

| When | Do this |
|---|---|
| `infra/control-plane-deploy/template.yml` changes | Merge, run `bootstrap.sh`, rerun the workflow |
| A Cognito user pool is added to the account | Run `bootstrap.sh`, because the protected list is a snapshot |
| The Studio's user pool or app client is replaced | Rerun the Studio build on `main` (it rewrites the SSM parameters), then rerun the control plane workflow |
| Any other `infra/` template changes | Rerun that stack's command above |
| A private setting changes | Edit your values file, run `write-deploy-context.sh`, rerun the workflow |
| The Google client changes or rotates | Change the Amplify secrets `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` and rebuild the Studio (see [google-sign-in.md](google-sign-in.md)); the control plane is not involved |
| Someone joins or leaves the operators | Run `add-operator.sh` (with `--remove` to take the role away) |

Adding a step the pipeline doesn't perform? Add it to this guide in the same change.

## Not yet proven

This order comes from the templates and from setting up one existing account, not from a clean run in an empty account.
In that account the control plane deployed after several permission fixes, now in the template. Running a real job
also needs a worker image in `babulus-worker`, which nothing builds yet.
