package org.nanhaiplus.fixture.client;

import android.accounts.Account;
import android.accounts.AccountManager;
import android.accounts.AuthenticatorException;
import android.accounts.OperationCanceledException;
import android.app.Activity;
import android.os.Bundle;
import android.util.Log;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.io.IOException;

public final class ClientActivity extends Activity {
    private static final String TYPE = "org.nanhaiplus.fixture.account";
    private static final String NAME = "synthetic";
    private static final String TOKEN_TYPE = "default";
    private TextView result;
    private boolean clientA;

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        clientA = getPackageName().equals("org.nanhaiplus.fixture.clienta");
        LinearLayout view = new LinearLayout(this);
        view.setOrientation(LinearLayout.VERTICAL);
        result = new TextView(this);
        view.addView(result);
        if (clientA) addButton(view, "Open synthetic login", this::login);
        addButton(view, clientA ? "Request synthetic token" : "Check cross-UID denial",
                this::requestToken);
        setContentView(view);
    }

    private void addButton(LinearLayout view, String label, Runnable action) {
        Button button = new Button(this);
        button.setText(label);
        button.setOnClickListener(ignored -> action.run());
        view.addView(button);
    }

    private void login() {
        show("LOGIN_PENDING");
        AccountManager.get(this).addAccount(TYPE, TOKEN_TYPE, null, null, this, future -> {
            try {
                Bundle response = future.getResult();
                boolean valid = NAME.equals(response.getString(AccountManager.KEY_ACCOUNT_NAME))
                        && TYPE.equals(response.getString(AccountManager.KEY_ACCOUNT_TYPE));
                show(valid ? "LOGIN_RETURNED_TO_A" : "LOGIN_BAD_RESULT");
            } catch (OperationCanceledException e) {
                show("LOGIN_CANCELED");
            } catch (AuthenticatorException | IOException e) {
                show("LOGIN_FAILED_" + e.getClass().getSimpleName());
            }
        }, null);
    }

    private void requestToken() {
        Account account = new Account(NAME, TYPE);
        show("TOKEN_PENDING");
        try {
            AccountManager.get(this).getAuthToken(account, TOKEN_TYPE, null, false, future -> {
                try {
                    String token = future.getResult().getString(AccountManager.KEY_AUTHTOKEN);
                    boolean received = token != null && !token.isEmpty();
                    if (clientA) {
                        show(received && token.startsWith("synthetic-")
                                ? "A_TOKEN_OK" : "A_TOKEN_BAD_RESULT");
                    } else {
                        show(received ? "B_UNEXPECTED_TOKEN" : "B_TOKEN_EMPTY");
                    }
                } catch (IllegalArgumentException | SecurityException e) {
                    show(clientA ? "A_TOKEN_REJECTED" : "B_TOKEN_DENIED");
                } catch (AuthenticatorException e) {
                    show(clientA ? "A_TOKEN_AUTH_ERROR" : "B_TOKEN_AUTH_ERROR");
                } catch (OperationCanceledException | IOException e) {
                    show("TOKEN_INCONCLUSIVE_" + e.getClass().getSimpleName());
                }
            }, null);
        } catch (IllegalArgumentException | SecurityException e) {
            show(clientA ? "A_TOKEN_REJECTED" : "B_TOKEN_DENIED");
        }
    }

    private void show(String value) {
        result.setText(value);
        Log.i("NHAccountFixture", (clientA ? "A " : "B ") + value);
    }
}
