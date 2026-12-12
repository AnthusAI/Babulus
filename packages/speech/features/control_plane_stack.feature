Feature: The control plane deploys as one Babulus stack that takes its sign-in from the Studio

  The control plane has never been deployed to the production AWS account, so
  its names can carry the merged product's name from the first deploy. The
  stack is called BabulusControlPlane and the worker image repository is
  babulus-worker. There is one sign-in: operators sign in with Google on the
  Studio's (babul.us) user pool, so this stack owns no user pool, app client,
  Google secret or hosted sign-in domain. Its API Gateway JWT authorizer reads
  the Studio pool's id and app client ids from the SSM parameters the Studio's
  Amplify backend publishes. Every check here reads the synthesized template,
  so nothing is deployed and no AWS credentials are needed.

  Scenario: The synthesized stack carries the Babulus names
    Given the control plane app is synthesized
    Then the stack is named "BabulusControlPlane"
    And the worker image repository is named "babulus-worker"

  Scenario: The worker image repository keeps only the newest images
    Each worker image is several GB and is billed for storage every day it
    stays. The Batch job definition pulls the newest push, so older images
    are expired once more than five are stored.
    Given the control plane app is synthesized
    Then the worker image repository expires images beyond the newest 5

  Scenario: The stack owns no user pool, Google secret or sign-in domain
    Given the control plane app is synthesized
    Then the stack has no Cognito user pool, app client, identity provider or domain
    And the stack has no Secrets Manager secret

  Scenario: The JWT authorizer trusts the Studio pool named in SSM
    Given the control plane app is synthesized
    Then the API has one JWT authorizer whose issuer is built from the SSM parameter "/babulus/studio/main/auth/user-pool-id"
    And that authorizer's audiences come from the SSM parameter "/babulus/studio/main/auth/client-ids"

  Scenario: The router checks tokens against the same Studio pool and clients
    Given the control plane app is synthesized
    Then the router's user pool and allowed clients are the same SSM parameters
    And no authorizer function remains

  Scenario: The cloud switch route is behind the operator authorizer and the browser may call it
    Given the control plane app is synthesized
    Then the route "PATCH /sites/{id}" requires the JWT authorizer
    And the route "GET /sites" requires the JWT authorizer
    And the API allows the PATCH method from a browser

  Scenario: The CDN can read finished audio and video but not the content store
    The content store holds voice reference clips and video inputs. Those
    must never be reachable through the CDN, so CloudFront's read grant on
    the bucket names only the audio and video prefixes.
    Given the control plane app is synthesized
    Then the CDN may read only the audio and video prefixes of the audio bucket
