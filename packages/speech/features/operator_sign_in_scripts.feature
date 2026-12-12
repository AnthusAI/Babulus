Feature: A person makes operators with a script, on the Studio's user pool

  There is one sign-in: people use Google on the Studio's user pool, and the
  control plane accepts that pool's tokens. Only a person with an
  administrator session in the AWS account can make someone an operator, by
  adding them to the pool's operators group, which the Studio's Amplify
  backend creates empty. The operator script finds the pool from the
  parameter the Studio publishes, stops when it is signed in to the wrong
  account, and never makes a group itself. The roles script protects the
  Studio's pool and leaves out a control plane pool from an earlier deploy so
  the deploy that removes it is allowed to. These specs run the real scripts
  against a fake aws command, so no AWS access is needed.

  Scenario: The operator script stops when signed in to a different account
    Given a fake AWS account with the Studio pool, its operators group and a user who has signed in with Google
    When a person runs the operator script for a different account to add that user
    Then the script exits with status 2
    And nobody is in the operators group

  Scenario: The operator script adds a person who has signed in to the operators group
    Given a fake AWS account with the Studio pool, its operators group and a user who has signed in with Google
    When a person runs the operator script to add that user
    Then the script exits with status 0
    And that user is in the operators group
    And no group was created

  Scenario: The operator script does not create the group the Studio owns
    Given a fake AWS account with the Studio pool without an operators group and a user who has signed in with Google
    When a person runs the operator script to add that user
    Then the script exits with status 2
    And the output says the Studio must be deployed first
    And no group was created
    And nobody is in the operators group

  Scenario: The operator script stops when the Studio has not published its pool
    Given a fake AWS account where the Studio has not published its pool
    When a person runs the operator script to add that user
    Then the script exits with status 2
    And the output says the Studio must be deployed first
    And nobody is in the operators group

  Scenario: The operator script tells a person who has not signed in yet to do so first
    Given a fake AWS account with the Studio pool, its operators group and a user who has signed in with Google
    When a person runs the operator script to add someone who has never signed in
    Then the script exits with status 2
    And the output says the person must sign in once with Google first
    And nobody is in the operators group

  Scenario: The operator script uses the pool the Studio published and not another pool
    Given a fake AWS account with another pool beside the Studio pool and a user who has signed in with Google
    When a person runs the operator script to add that user
    Then the script exits with status 0
    And every pool call named the Studio pool

  Scenario: The operator script can take the role away
    Given a fake AWS account with the Studio pool and an operator
    When a person runs the operator script to remove that user
    Then the script exits with status 0
    And nobody is in the operators group

  Scenario: The roles script protects the Studio's pool and leaves out the control plane's old one
    Given a fake AWS account with the Studio pool and a control plane pool from an earlier deploy
    When a person plans the deploy roles with the bootstrap script
    Then the change set protects only the Studio pool

  Scenario: The roles script takes no Google secret
    Given a fake AWS account with the Studio pool and a control plane pool from an earlier deploy
    When a person plans the deploy roles with the bootstrap script
    Then the change set is created without a Google secret parameter

  Scenario: The private settings are stored exactly as given
    Given a fake AWS account whose deploy context already holds other settings
    When a person writes new private settings
    Then the script exits with status 0
    And the stored deploy context is exactly the new settings

  Scenario: The operator script is bash, strict, and uses only braced variables
    Given the operator script is read
    Then the script runs under bash with strict settings and valid syntax
    And no variable in the script is written without braces
    And the script holds no twelve digit account id or email address

  Scenario: The setup guide checks the Studio's sign-in before the deploy and makes the first operator last
    Given the setup guide for sign-in and operators is read
    Then the guide names the Studio sign-in check, bootstrap.sh, the deploy, the first sign-in and add-operator.sh in that order
    And the guide no longer names a Google client script
