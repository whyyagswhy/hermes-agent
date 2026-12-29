"""Localized one-time-code labels for the vault login classifier."""

from __future__ import annotations

import pytest

from agent.vault_login_classifier import LoginControl, classify_otp_controls


@pytest.mark.parametrize(
    "label",
    [
        "Verification code",
        "Code de vérification",
        "Code reçu",
        "Saisissez le code à 6 chiffres",
        "Código de verificación",
        "Código de segurança",
        "Sicherheitscode",
        "Bestätigungscode",
    ],
)
def test_localized_one_time_code_labels_classify(label):
    controls = [LoginControl("", 0, 0, label, "", "text", 6)]
    found = classify_otp_controls(controls)
    assert len(found) == 1 and found[0].token == "one-time-code", label


@pytest.mark.parametrize("label", ["Zip code", "Promo code", "Postal code", "Country code", "Search"])
def test_non_otp_code_labels_stay_unclassified(label):
    controls = [LoginControl("", 0, 0, label, "", "text", 6)]
    assert classify_otp_controls(controls) == [], label
