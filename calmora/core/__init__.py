"""
core package - everything that is NOT the user interface.

The core layer holds the database, security, data structures and the
"services" (business logic). It never imports customtkinter, which means:
  * it can be tested automatically without opening a window (see tests/), and
  * the GUI can be changed without breaking the rules underneath it.
"""
