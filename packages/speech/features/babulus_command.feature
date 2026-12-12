Feature: The babulus command
  The speech package is distributed as babulus-speech and its command line
  is babulus.

  Scenario: The babulus command runs the speech CLI entry point
    Given the babulus-speech package metadata
    Then the "babulus" command runs "babulus_speech.cli:app"

  Scenario: The babulus command lists the command groups
    When I run the babulus command with "--help"
    Then the command succeeds
    And the command output lists "login"
    And the command output lists "job"
    And the command output lists "cost"

  Scenario Outline: Speech request identity (the fake backend is the same on every platform)
    Given the text "Hello world."
    When the speech request key is computed for backend "<backend>" and voice "<voice>"
    Then the speech request key is "<key>"

    Examples:
      | backend | voice    | key                                                              |
      | fake    | default  | 0302756e9ac01e5677ff0746ae72c7846a017b3c6accca91b226b09ba868a9e0 |

  Scenario Outline: Kokoro speech request identity on each platform
    Given the text "Hello world."
    And Kokoro runs on "<runtime>"
    When the speech request key is computed for backend "kokoro" and voice "af_heart"
    Then the speech request key is "<key>"

    Examples:
      | runtime | key                                                              |
      | mlx     | 8c895c8b1e846f449cbed7b0b0809bd821069c6016d2f27d10e76978156f70dc |
      | torch   | 9072c206e5389334d420f985bc67daefd2d350fc108159ae8474937b6182f4a0 |
