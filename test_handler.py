import pytest
from decimal import Decimal
from handler import execute_action, handle_webhook, KinshipEngine

def test_calculate_kinship_probability_invariants():
    """Test primary kinship calculation with specific payload requirements."""
    payload = {
        "user_id": "fb_1029384756",
        "target_friend_id": "fb_9876543210",
        "affinity_threshold": 0.85
    }
    result = execute_action("calculate_kinship_probability", payload, {})
    
    assert "affinity_score" in result
    assert isinstance(result["affinity_score"], float)
    assert "is_match" in result
    assert isinstance(result["is_match"], bool)
    assert len(result["confidence_interval"]) == 2
    assert result["confidence_interval"][0] == round(result["affinity_score"] - 0.05, 4)
    assert result["confidence_interval"][1] == round(result["affinity_score"] + 0.05, 4)

def test_b2b_actions_edge_cases():
    """Test secondary actions with realistic B2B edge cases."""
    ctx = {"pix_key": "test_key_999", "access_token": "valid_token_abc"}
    
    # Test VIP Purchase with high precision amount
    payload_vip = {"crono_coins_amount": 1500.50, "currency": "BRL"}
    vip_res = execute_action("process_vip_badge_purchase", payload_vip, ctx)
    
    assert vip_res["status"] == "pending_payment"
    assert vip_res["net_amount"] == 1447.98  # 1500.50 - 3.5% (52.52)
    assert "pix_code" in vip_res
    assert "test_key_999" in vip_res["pix_code"]
    
    # Test Notification with valid token
    payload_notif = {"user_id": "user_123"}
    notif_res = execute_action("trigger_affinity_notification", payload_notif, ctx)
    assert notif_res["status"] == "queued"
    assert notif_res["recipient"] == "user_123"

def test_handle_webhook_logic():
    """Test webhook classification for Meta/Asaas events."""
    # Test successful payment
    res_paid = handle_webhook("orders/paid", {"customer_id": "cust_001"}, {})
    assert res_paid["handled"] is True
    assert res_paid["data"]["action"] == "activate_badge"
    assert res_paid["data"]["user"] == "cust_001"
    
    # Test failed payment
    res_fail = handle_webhook("payment.failed", {}, {})
    assert res_fail["handled"] is True
    assert res_fail["data"]["action"] == "notify_retry"
    
    # Test unknown event
    res_unknown = handle_webhook("unknown.event", {}, {})
    assert res_unknown["handled"] is False

def test_boundary_and_invalid_resilience():
    """Test system resilience against boundary values and invalid inputs."""
    # Test zero amount purchase
    ctx = {"pix_key": "000"}
    res_zero = execute_action("process_vip_badge_purchase", {"crono_coins_amount": 0}, ctx)
    assert res_zero["net_amount"] == 0.0
    
    # Test missing keys in payload (should raise KeyError)
    with pytest.raises(KeyError):
        execute_action("calculate_kinship_probability", {}, {})
        
    # Test invalid action
    with pytest.raises(ValueError, match="Unknown action"):
        execute_action("malicious_action", {}, {})

def test_kinship_engine_internals():
    """Direct test of static engine methods."""
    # Test PIX CRC16-CCITT mock generation
    pix = KinshipEngine.generate_pix_brcode(Decimal("10.00"), "KEY123")
    assert pix.startswith("00020126360014br.gov.bcb.pix0114KEY123")
    assert "6304" in pix
    
    # Test HMAC signature validation
    secret = "super_secret"
    payload = b"test_data"
    import hmac, hashlib
    sig = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    
    assert KinshipEngine.validate_meta_signature(payload, sig, secret) is True
    assert KinshipEngine.validate_meta_signature(payload, "wrong_sig", secret) is False