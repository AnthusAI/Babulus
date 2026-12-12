Feature: Operator authentication on the Babulus API
  There is one sign-in. Operators sign in with Google on the Studio's user pool
  (the same pool people use on babul.us) and present that pool's access token
  to the narration API, whether they come from the web app or from `babulus
  login` on a local GPU worker. API Gateway's JWT authorizer turns away tokens
  that are not from that pool or not issued to one of the Studio's app clients.
  The router then checks, on every operator route, the token's signature
  against the pool's published signing keys, its issuer, its expiry, that it is
  an access token issued to a Studio app client, and that its user is in the
  operators group. Anyone with a Google account can sign in to the pool, so
  only a person with AWS access can make a user an operator. A Batch worker
  that is not an operator may only touch the one job whose single-use job
  token it holds; that token is not a Cognito token. Nothing else gets
  through: not a forged token, not an expired token, not a token from another
  pool, and not a bare "Bearer" header with an arbitrary value.

  Scenario: An operator route admits a Studio pool access token in the operators group
    Given the operator presents an operator access token signed by the Studio user pool
    When that token calls the admin overview
    Then the API answers successfully

  Scenario Outline: Operator routes refuse tokens that are not operator access tokens
    Given the operator presents <token description>
    When that token calls the admin overview
    Then the API refuses the request as forbidden

    Examples:
      | token description                                        |
      | an operator access token signed by a key the pool never published |
      | an operator access token that expired an hour ago        |
      | an operator ID token signed by the Studio user pool      |
      | an operator access token issued to an unknown client     |
      | an access token for a pool user outside the operators group |
      | an access token for a pool user in some other group      |
      | an operator access token issued by a different user pool |
      | an unsigned operator access token                        |
      | an operator access token signed with a shared secret     |
      | the bare bearer value "x"                                |

  Scenario: An operator route refuses a request without a bearer token
    Given the operator presents no authorization header
    When that token calls the admin overview
    Then the API refuses the request as forbidden

  Scenario Outline: Job mutation routes reject a bare bearer header
    Given a pending job awaiting a worker
    And the operator presents the bare bearer value "x"
    When that token calls the job <route> route
    Then the API refuses the request as forbidden
    And the job is still pending and unclaimed

    Examples:
      | route          |
      | claim          |
      | done           |
      | failed         |
      | presign-upload |

  Scenario Outline: Job claims reject forged, expired and non-operator tokens
    Given a pending job awaiting a worker
    And the operator presents <token description>
    When that token calls the job claim route
    Then the API refuses the request as forbidden
    And the job is still pending and unclaimed

    Examples:
      | token description                                        |
      | an operator access token signed by a key the pool never published |
      | an operator access token that expired an hour ago        |
      | an access token for a pool user outside the operators group |
      | an operator access token issued by a different user pool |

  Scenario: A Batch worker holding the job token may claim that job
    Given a pending job awaiting a worker
    And the worker presents the job's own single-use job token
    When that token calls the job claim route
    Then the API answers successfully
    And the job is claimed

  Scenario: An operator's local worker may claim a job with a Studio pool access token
    Given a pending job awaiting a worker
    And the operator presents an operator access token signed by the Studio user pool
    When that token calls the job claim route
    Then the API answers successfully
    And the job is claimed
