from importlib.metadata import version

import caelum


def test_package_is_installed():
    assert caelum.__name__ == "caelum"
    assert version("caelum") == "0.1.0"
