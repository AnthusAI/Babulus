Feature: Permanent narration links and site origin checks

  The narration API gives back a permanent CDN link for finished audio and
  video, named by the content hash, so a link saved on a page keeps working.
  A browser may use a site's key only from an origin the site registered.
  Server-to-server callers, which send no Origin header, are not browsers and
  are let through with the key. Workers and their claims are not affected.

  Scenario: A finished narration is read back with a permanent link
    Given a site "blog" registered for the origin "https://blog.example"
    And a finished narration with content hash "abc123" for "blog"
    When the site reads the narration from the origin "https://blog.example"
    Then the audio link is "https://audio.example.com/audio/abc123.wav"
    And the audio link carries no expiry or signature

  Scenario: A finished video is listed with a permanent link
    Given a finished video with content hash "def456"
    When an operator reads the video
    Then the output link is "https://audio.example.com/video/def456.mp4"

  Scenario: A registered origin may create a narration
    Given a site "blog" registered for the origin "https://blog.example"
    When the site creates a narration from the origin "https://blog.example"
    Then the narration request is accepted

  Scenario: An origin that differs only in case or a trailing slash is accepted
    Given a site "blog" registered for the origin "https://blog.example"
    When the site creates a narration from the origin "HTTPS://Blog.Example/"
    Then the narration request is accepted

  Scenario: An unregistered origin cannot create a narration
    Given a site "blog" registered for the origin "https://blog.example"
    When the site creates a narration from the origin "https://other.example"
    Then the narration request is refused with "origin_not_allowed"

  Scenario: An unregistered origin cannot read a narration
    Given a site "blog" registered for the origin "https://blog.example"
    And a finished narration with content hash "abc123" for "blog"
    When the site reads the narration from the origin "https://other.example"
    Then the narration request is refused with "origin_not_allowed"

  Scenario: A site with no registered origins accepts no browser origin
    Given a site "blog" registered with no origins
    When the site creates a narration from the origin "https://blog.example"
    Then the narration request is refused with "origin_not_allowed"

  Scenario: A server-to-server call with no Origin header is accepted
    Given a site "blog" registered for the origin "https://blog.example"
    When the site creates a narration with no origin
    Then the narration request is accepted

  Scenario: A worker reads its job with the job token whatever the origin
    Given a site "blog" registered for the origin "https://blog.example"
    And a finished narration with content hash "abc123" for "blog"
    When a worker reads the narration with the job token from the origin "https://other.example"
    Then the narration request is accepted
