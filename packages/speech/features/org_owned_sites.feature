Feature: Sites belong to an organization, and its members manage them

  A narration site belongs to the Prospectus Account (the Studio's org) that
  created it, not to the operators group. Any member of that Account may
  create a site, copy its key, edit its allowed origins and voice, and see and
  regenerate its narrations. Membership is the Cognito groups on the person's
  verified access token: the Studio's sign-in puts each person in one group per
  Account, named for the Account's id, and the Studio's data layer authorizes
  by the same groups. A person outside the Account is refused, and an
  operator can still see every site. Turning cloud generation on costs money
  and needs a billing Account, so it stays an operator action: a member sees
  the switch but cannot change it.

  Rule: A member creates and sees their organization's sites

    Scenario: A member creates a site and sees it in their list
      Given "maya" is a member of the organization "acme"
      When "maya" creates a site "Acme blog" for "acme"
      Then the response is 201
      And the new site's key is returned once
      And the site "Acme blog" is stored as owned by "acme"
      And listing sites as "maya" shows "Acme blog"

    Scenario: A member reads the site's key, origins and voice
      Given "maya" is a member of the organization "acme"
      And the organization "acme" has a site "Acme blog"
      When "maya" reads the site "Acme blog"
      Then the response is 200
      And the site shows its key, its allowed origins and the default voice

    Scenario: A member lists only their own organization's sites
      Given "maya" is a member of the organization "acme"
      And the organization "acme" has a site "Acme blog"
      And the organization "zen" has a site "Zen notes"
      When "maya" lists the sites
      Then the listed sites are "Acme blog"
      And no listed site shows a key

    Scenario: A site needs an organization when a member creates it
      Given "maya" is a member of the organization "acme"
      When "maya" creates a site "Orphan" with no organization
      Then the response is 400
      And no site is stored

  Rule: A person outside the organization is refused

    Scenario: A non-member cannot create a site for the organization
      Given "maya" is a member of the organization "acme"
      When "maya" creates a site "Sneaky" for "zen"
      Then the response is 403
      And no site is stored

    Scenario Outline: A non-member cannot touch another organization's site
      Given "maya" is a member of the organization "acme"
      And the organization "zen" has a site "Zen notes"
      When "maya" <action> the site "Zen notes"
      Then the response is 403
      And the site "Zen notes" is unchanged

      Examples:
        | action                        |
        | reads                         |
        | renames                       |
        | deletes                       |
        | lists the narrations of       |

    Scenario: A non-member cannot list another organization's sites by naming it
      Given "maya" is a member of the organization "acme"
      When "maya" lists the sites of "zen"
      Then the response is 403

    Scenario: Someone with no token is refused
      Given the organization "acme" has a site "Acme blog"
      When someone with no token lists the sites
      Then the response is 403

  Rule: An operator sees every site

    Scenario: An operator lists the sites of every organization
      Given the organization "acme" has a site "Acme blog"
      And the organization "zen" has a site "Zen notes"
      When an operator lists all sites
      Then the listed sites are "Acme blog" and "Zen notes"

    Scenario: An operator reads any site
      Given the organization "zen" has a site "Zen notes"
      When an operator reads the site "Zen notes"
      Then the response is 200

  Rule: Members edit their site, but not the cloud switch

    Scenario: A member sets the allowed origins and the voice
      Given "maya" is a member of the organization "acme"
      And the organization "acme" has a site "Acme blog"
      When "maya" sets the origins of "Acme blog" to "https://Acme.example/" and "http://localhost:3000"
      And "maya" sets the voice of "Acme blog" to "bf_emma"
      Then the site "Acme blog" allows only "https://acme.example" and "http://localhost:3000"
      And the site "Acme blog" speaks with "bf_emma"

    Scenario Outline: A member cannot save an origin or voice that is malformed
      Given "maya" is a member of the organization "acme"
      And the organization "acme" has a site "Acme blog"
      When "maya" sends the body <body> to change "Acme blog"
      Then the response is 400

      Examples:
        | body                                          |
        | {"allowed_origins": ["acme.example"]}         |
        | {"allowed_origins": ["https://a.example/x"]}  |
        | {"allowed_origins": "https://a.example"}      |
        | {"voice_id": "../etc"}                        |
        | {"voice_id": 7}                               |

    Scenario Outline: A member cannot turn cloud generation on or change its account
      Given "maya" is a member of the organization "acme"
      And the organization "acme" has a site "Acme blog"
      When "maya" sends the body <body> to change "Acme blog"
      Then the response is 403
      And the site "Acme blog" still has cloud off

      Examples:
        | body                                                          |
        | {"cloud_enabled": true, "account_id": "<acme>"}               |
        | {"cloud_enabled": false}                                      |
        | {"account_id": "<acme>"}                                      |

    Scenario: A member revokes their site's key
      Given "maya" is a member of the organization "acme"
      And the organization "acme" has a site "Acme blog"
      When "maya" deletes the site "Acme blog"
      Then the response is 200
      And the site "Acme blog" is gone

  Rule: Members see and regenerate their site's narrations

    Scenario: A member lists a site's narrations, newest first, with permanent links
      Given "maya" is a member of the organization "acme"
      And the organization "acme" has a site "Acme blog"
      And the site "Acme blog" has a finished narration "first" and then a finished narration "second"
      When "maya" lists the narrations of the site "Acme blog"
      Then the narrations are "second" then "first"
      And every finished narration has a permanent audio link
      And no narration shows a job token or a site key

    Scenario: A member regenerates a finished narration
      Given "maya" is a member of the organization "acme"
      And the organization "acme" has a site "Acme blog"
      And the site "Acme blog" has a finished narration "first" and then a finished narration "second"
      When "maya" regenerates the narration "first" of the site "Acme blog"
      Then the response is 200
      And the narration "first" is pending again

    Scenario: A narration of another site cannot be regenerated through this one
      Given "maya" is a member of the organization "acme"
      And the organization "acme" has a site "Acme blog"
      And the organization "zen" has a site "Zen notes"
      And the site "Zen notes" has a finished narration "zen-one" and then a finished narration "zen-two"
      When "maya" regenerates the narration "zen-one" of the site "Acme blog"
      Then the response is 403
      And the narration "zen-one" is still finished

    Scenario: A non-member cannot regenerate a narration
      Given "maya" is a member of the organization "acme"
      And the organization "zen" has a site "Zen notes"
      And the site "Zen notes" has a finished narration "zen-one" and then a finished narration "zen-two"
      When "maya" regenerates the narration "zen-one" of the site "Zen notes"
      Then the response is 403
      And the narration "zen-one" is still finished
