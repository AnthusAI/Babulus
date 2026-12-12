Feature: A local GPU worker works with the Studio sign-in

  The cloud generation mechanism is unchanged by the one sign-in: a worker on
  the operator's own hardware claims a job first, and AWS Batch takes over
  only if the local worker does not. The local worker signs in with `babulus
  login` on the Studio's user pool, so its bearer token is a Studio pool
  access token. It lists, claims, renews, uploads and completes through the
  same client the worker daemon uses, here against the real router with no
  network. The Batch runner never signs in: it redeems the job's single-use
  token, which is not a Cognito token.

  Scenario: A worker signed in on the Studio pool claims, renews, uploads and completes a job
    Given a pending job awaiting a worker
    And the worker's client signs in with a Studio pool access token in the operators group
    When the worker's client lists, claims, renews, asks to upload and completes the job
    Then every call was answered successfully
    And the job is done with the claim owner "local:studio-worker"

  Scenario: A worker signed in as someone outside the operators group cannot claim
    Given a pending job awaiting a worker
    And the worker's client signs in with a Studio pool access token for a person outside the operators group
    When the worker's client tries to claim the job
    Then the worker's client is refused with status 403
    And the job is still pending and unclaimed

  Scenario: The Batch runner redeems the job token without any sign-in and then claims
    Given a pending job awaiting a worker
    And the Batch runner's client holds the job's single-use job token
    When the Batch runner's client redeems the job token and claims the job
    Then every call was answered successfully
    And the job is claimed
