/*
 * Westlake: Android's account picker answered by the account manager's process (LocalAccounts.chooseFor).
 */
package adapter.core;

import android.accounts.Account;

import java.util.List;

/** The account manager's own process runs the picker's rule for a verified package (PlayServicesChannel). */
public final class AccountChooser {
    private AccountChooser() {}

    public static Account choose(String packageName, String[] types, List<Account> allowed, boolean alwaysPrompt,
            int[] count) {
        return LocalAccounts.chooseFor(packageName, types, allowed, alwaysPrompt, count);
    }
}
