Feature: babul.us hosts the narration embed
  As a publisher
  I want one fixed babul.us address for the narration embed script
  So that I can add narration to a page with a single script tag

  The Studio build compiles packages/embed and copies it into the Studio's static
  files at /embed/v1/babulus.js. The copy is build output, so it is not committed.

  Scenario: The Studio build produces the embed at the fixed path
    Given the Studio's package scripts
    Then the build runs the embed copy step first
    And the embed copy step writes the embed into the Studio's public folder
    And the copied embed is not committed

  Scenario: The Amplify build goes through the embed copy step
    Given the Amplify build file
    Then the Studio frontend builds with npm run build

  Scenario: The fixed path is cached briefly
    Given the Studio's Next.js configuration
    Then the embed path is cached for five minutes

  Scenario: Every embed snippet points at babul.us
    Given the files that print an embed snippet
    Then none of them points at aurit.us
    And each of them points at the hosted embed address
