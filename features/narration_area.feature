Feature: The Narration area in the babul.us web app

  Narration sites are managed inside the Studio, not in a separate operator
  app. Anyone signed in to an organization sees that organization's sites and
  can copy a site's key and embed snippet. The Operations page, with workers,
  costs and the cloud queue switch, is for operators only: it is not offered to
  anyone else, and the API refuses them anyway. Narrations run on a local GPU
  worker first, and the Operations page makes that state visible. Nothing here
  calls the narration API: its client is exercised against a fake.

  Rule: The embed snippet carries everything a page needs

    Scenario: The snippet names the hosted script, the site key and the API
      Given a site with the key "k-123" and the API "https://api.example.test"
      When the embed snippet is written
      Then the snippet loads "https://babul.us/embed/v1/babulus.js"
    And the snippet has no attribute "data-babulus-name"
    And the snippet has no attribute "data-babulus-byline"
      And the snippet has the attribute "data-babulus-site-key" set to "k-123"
      And the snippet has the attribute "data-babulus-api" set to "https://api.example.test"
      And the snippet has no attribute "data-babulus-voice"

    Scenario: A site's own voice is written into the snippet
      Given a site with the key "k-123" and the API "https://api.example.test"
      And the site speaks with "bf_emma"
      When the embed snippet is written
      Then the snippet has the attribute "data-babulus-voice" set to "bf_emma"

    Scenario: The default voice is left to the embed's own default
      Given a site with the key "k-123" and the API "https://api.example.test"
      And the site speaks with "af_heart"
      When the embed snippet is written
      Then the snippet has no attribute "data-babulus-voice"

    Scenario: The voice list starts with the default Kokoro voice
      Then the first voice offered is "af_heart"
      And every voice offered is a well-formed voice id

  Rule: Operations is only for operators

    Scenario: A member of an organization is not offered Operations
      Given a person in the groups "11111111-1111-4111-8111-111111111111"
      When the Narration navigation is built
      Then the navigation offers "Sites"
      And the navigation does not offer "Operations"

    Scenario: An operator is offered Operations
      Given a person in the groups "11111111-1111-4111-8111-111111111111, operators"
      When the Narration navigation is built
      Then the navigation offers "Sites"
      And the navigation offers "Operations"

    Scenario: Only operators may change the cloud switch
      Given a person in the groups "11111111-1111-4111-8111-111111111111"
      Then that person cannot change the cloud switch
      Given a person in the groups "operators"
      Then that person can change the cloud switch

  Rule: The Operations page shows local first, cloud as the fallback

    Scenario: Waiting, local and cloud jobs are told apart
      Given these queued narrations
        | status  | worker_type | claimed_by      | waiting_reason |
        | pending |             |                 | cloud_off      |
        | pending |             |                 |                |
        | claimed | local       | laptop-gpu      |                |
        | claimed | local       | laptop-gpu      |                |
        | claimed | batch       | batch:job-1     |                |
      When the workers are summarized
      Then 2 narrations are waiting for a local worker
      And the local worker "laptop-gpu" has 2 narrations
      And 1 narration is running in the cloud

    Scenario: A narration that is waiting says why the cloud has not taken it
      Then the waiting label for "cloud_off" says the cloud is off
      And the waiting label for no reason says the fallback timer is running

  Rule: The client signs every call with the Studio session

    Scenario: A member's calls carry the access token and the organization
      Given a narration API that accepts the token "access-token-1"
      When the member lists the sites of the organization "org-1"
      And the member creates the site "Blog" for the organization "org-1"
      Then every call carried the bearer token "access-token-1"
      And the create call named the organization "org-1"

    Scenario: A refused call tells the person why
      Given a narration API that refuses with 403 and "operator_auth_required"
      When the member turns cloud on for a site
      Then the person is told "Only an operator can do that."
