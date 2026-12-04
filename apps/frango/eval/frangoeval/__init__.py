"""frango's evaluation harness.

Dev-only tooling. Nothing here ships, and the Go app never imports it.
It exists to answer three questions from one corpus: which model extracts a
set (#11), whether an intent router pays for itself (#20), and whether voice
goes through ASR or straight into an audio model (#19).
"""

__version__ = "0.1.0"
