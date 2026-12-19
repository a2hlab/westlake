package org.nanhaiplus.fixture.auth;

import android.accounts.Account;
import android.accounts.AccountAuthenticatorResponse;
import android.accounts.AccountManager;
import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.Collections;

public final class LoginActivity extends Activity {
    private String ticket;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        ticket = getIntent().getStringExtra(FixtureService.LOGIN_TICKET);
        AccountAuthenticatorResponse response = FixtureService.loginResponse(ticket, false);
        if (response == null) {
            finish();
            return;
        }
        response.onRequestContinued();
        LinearLayout view = new LinearLayout(this);
        view.setOrientation(LinearLayout.VERTICAL);
        TextView text = new TextView(this);
        text.setText("Allow Client A to use the synthetic account?");
        view.addView(text);
        Button confirm = new Button(this);
        confirm.setText("Allow and return");
        confirm.setOnClickListener(ignored -> complete());
        view.addView(confirm);
        Button cancel = new Button(this);
        cancel.setText("Cancel");
        cancel.setOnClickListener(ignored -> finish());
        view.addView(cancel);
        setContentView(view);
    }

    @Override public void finish() {
        AccountAuthenticatorResponse response = FixtureService.loginResponse(ticket, true);
        if (response != null) response.onError(AccountManager.ERROR_CODE_CANCELED, "Canceled");
        super.finish();
    }

    private void complete() {
        AccountAuthenticatorResponse response = FixtureService.loginResponse(ticket, true);
        if (response == null) {
            finish();
            return;
        }
        AccountManager manager = AccountManager.get(this);
        Account account = new Account(FixtureService.NAME, FixtureService.TYPE);
        boolean saved = manager.addAccountExplicitly(account, null, null,
                Collections.singletonMap(FixtureService.CLIENT_A, AccountManager.VISIBILITY_VISIBLE));
        if (!saved) {
            for (Account existing : manager.getAccountsByType(FixtureService.TYPE)) {
                if (existing.equals(account)) {
                    saved = manager.setAccountVisibility(account, FixtureService.CLIENT_A,
                            AccountManager.VISIBILITY_VISIBLE);
                    break;
                }
            }
        }
        if (saved) {
            Bundle result = FixtureService.accountResult();
            setResult(RESULT_OK, new Intent().putExtras(result));
            response.onResult(result);
        } else {
            response.onError(AccountManager.ERROR_CODE_BAD_ARGUMENTS, "Unable to save synthetic account");
        }
        super.finish();
    }
}
