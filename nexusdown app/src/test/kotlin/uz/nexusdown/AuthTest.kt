package uz.nexusdown

import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import java.time.Instant

class AuthTest {
    @Test fun unlimitedPremiumIsAvailableOffline() {
        val record=accountFrom(JSONObject("""{"premium":true,"name":"@test","premium_expires_at":null}"""))
        assertTrue(record.copy(offline=true).active())
        assertNull(record.expires)
    }

    @Test fun expiryIsRespectedWithoutNetwork() {
        val whenDue="2026-02-03T04:05:06.123456Z"
        val account=Account("test",true,whenDue,offline=true)
        val time=Instant.parse(whenDue)
        assertTrue(account.active(time.minusSeconds(1)))
        assertFalse(account.active(time))
        assertFalse(account.active(time.plusSeconds(1)))
        assertFalse(account.copy(premium=false).active(time.minusSeconds(1)))
        assertFalse(account.copy(expires="not a date").active(time))
    }

    @Test fun loginErrorsAreDistinct() {
        val reasons=listOf("banned","invalid_code","expired_code","too_many_attempts")
        assertEquals(4,reasons.map(::loginError).distinct().size)
    }
}
