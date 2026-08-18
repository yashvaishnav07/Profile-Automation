Chrome Profile Labeler — persistent Linux install

This build is intended to be packaged as a CRX and registered through
Google Chrome's Linux external-extension preferences directory.

Use:
    install_chrome_profile_labeler_persistent.py

The installer:
1. Packages this extension with a persistent signing key.
2. Registers the CRX under /opt/google/chrome/extensions/ (sudo required).
3. Launches each selected ~/ChromeProfiles profile normally once.
4. Opens setup.html in that profile to save its own full label and badge.
5. Closes the temporary setup launch.

Normal daily browsing should still use 03_chrome_profile_manager.py.
That manager does not need remote debugging or extension-install flags.
