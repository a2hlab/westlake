package adapter.activity;

import android.content.Intent;
import android.os.Build;
import android.os.Bundle;

/**
 * Credential Manager results from a credential provider's activity, in the form an app on Android 14+ reads.
 *
 * androidx.credentials (PendingIntentHandler) reads the result of the provider's activity from the extra
 * android.service.credentials.extra.GET_CREDENTIAL_RESPONSE: before API 34 as a Bundle of androidx keys, from API
 * 34 as the system's android.credentials.GetCredentialResponse. microG's IdentityCredentialChooserActivity (0.3.17,
 * still 0.3.18) always sets the Bundle, so an app on API 34+ found no response and its "Sign in with Google" failed
 * after the account was chosen (Audiomack, Medium; microG issue #3694). Westlake answers as Android 15, so the
 * results this process receives are given the API 34 form. A result that is already in it is left as it is.
 */
final class CredentialResults {
    private static final String GET_RESPONSE = "android.service.credentials.extra.GET_CREDENTIAL_RESPONSE";
    private static final String GET_EXCEPTION = "android.service.credentials.extra.GET_CREDENTIAL_EXCEPTION";
    private static final String CREATE_RESPONSE = "android.service.credentials.extra.CREATE_CREDENTIAL_RESPONSE";
    private static final String CREATE_EXCEPTION = "android.service.credentials.extra.CREATE_CREDENTIAL_EXCEPTION";
    private static final String CREDENTIAL_TYPE = "androidx.credentials.provider.extra.EXTRA_CREDENTIAL_TYPE";
    private static final String CREDENTIAL_DATA = "androidx.credentials.provider.extra.EXTRA_CREDENTIAL_DATA";
    private static final String CREATE_TYPE = "androidx.credentials.provider.extra.CREATE_CREDENTIAL_RESPONSE_TYPE";
    private static final String CREATE_DATA = "androidx.credentials.provider.extra.CREATE_CREDENTIAL_REQUEST_DATA";
    private static final String EXCEPTION_TYPE = "androidx.credentials.provider.extra.CREATE_CREDENTIAL_EXCEPTION_TYPE";
    private static final String EXCEPTION_MESSAGE = "androidx.credentials.provider.extra.CREATE_CREDENTIAL_EXCEPTION_MESSAGE";

    private CredentialResults() {}

    static Intent adapt(Intent data) {
        if (data == null || Build.VERSION.SDK_INT < 34) return data;
        try {
            Bundle extras = data.getExtras();
            if (extras == null) return data;
            Object value = extras.get(GET_RESPONSE);
            if (value instanceof Bundle) {
                Bundle bundle = (Bundle) value;
                String type = bundle.getString(CREDENTIAL_TYPE);
                Bundle credential = bundle.getBundle(CREDENTIAL_DATA);
                if (type != null && credential != null) {
                    data.putExtra(GET_RESPONSE, new android.credentials.GetCredentialResponse(
                            new android.credentials.Credential(type, credential)));
                    System.err.println("[WL-CREDENTIALS] get response of type " + type + " given its API 34 form");
                }
            }
            value = extras.get(CREATE_RESPONSE);
            if (value instanceof Bundle) {
                Bundle bundle = (Bundle) value;
                Bundle created = bundle.getBundle(CREATE_DATA);
                if (bundle.getString(CREATE_TYPE) != null && created != null) {
                    data.putExtra(CREATE_RESPONSE, new android.credentials.CreateCredentialResponse(created));
                    System.err.println("[WL-CREDENTIALS] create response given its API 34 form");
                }
            }
            value = extras.get(GET_EXCEPTION);
            if (value instanceof Bundle && ((Bundle) value).getString(EXCEPTION_TYPE) != null) {
                Bundle bundle = (Bundle) value;
                data.putExtra(GET_EXCEPTION, new android.credentials.GetCredentialException(
                        bundle.getString(EXCEPTION_TYPE), bundle.getString(EXCEPTION_MESSAGE)));
                System.err.println("[WL-CREDENTIALS] get exception " + bundle.getString(EXCEPTION_TYPE) + " given its API 34 form");
            }
            value = extras.get(CREATE_EXCEPTION);
            if (value instanceof Bundle && ((Bundle) value).getString(EXCEPTION_TYPE) != null) {
                Bundle bundle = (Bundle) value;
                data.putExtra(CREATE_EXCEPTION, new android.credentials.CreateCredentialException(
                        bundle.getString(EXCEPTION_TYPE), bundle.getString(EXCEPTION_MESSAGE)));
            }
        } catch (RuntimeException e) {
            System.err.println("[WL-CREDENTIALS] result left as it was: " + e);
        }
        return data;
    }
}
