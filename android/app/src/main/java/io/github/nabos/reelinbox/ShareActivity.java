package io.github.nabos.reelinbox;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Receives "Share → Save reel": asks which folder, sends the link, shows the
 * server's answer as a toast. Has no window of its own besides the dialogs.
 */
public class ShareActivity extends Activity {
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private final Handler ui = new Handler(Looper.getMainLooper());
    private String shared;
    private Api api;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        Intent in = getIntent();
        shared = in.getStringExtra(Intent.EXTRA_TEXT);
        if (shared == null || shared.isBlank()) {
            toast("Nothing to save: no link was shared");
            finish();
            return;
        }
        api = Api.fromPrefs(this);
        if (api == null) {
            toast("Set the server and token first");
            startActivity(new Intent(this, SettingsActivity.class));
            finish();
            return;
        }
        // Ask the server for its folders, but don't make the user wait on a slow
        // network: after 2.5 s, fall back to the list cached from last time.
        final boolean[] shown = {false};
        Runnable fallback = () -> {
            if (!shown[0]) { shown[0] = true; pickFolder(Api.cachedFolders(this)); }
        };
        ui.postDelayed(fallback, 2500);
        io.execute(() -> {
            try {
                List<String> folders = api.folders();
                Api.cacheFolders(this, folders);
                ui.post(() -> {
                    if (!shown[0]) {
                        shown[0] = true;
                        ui.removeCallbacks(fallback);
                        pickFolder(folders.isEmpty() ? Api.cachedFolders(this) : folders);
                    }
                });
            } catch (Exception e) {
                ui.post(fallback);
            }
        });
    }

    private void pickFolder(List<String> folders) {
        folders = new ArrayList<>(folders);
        if (!folders.contains("Inbox")) folders.add(0, "Inbox");   // the server's default
        List<String> items = new ArrayList<>();
        String last = Api.prefs(this).getString(Api.KEY_LAST_FOLDER, null);
        if (last != null && folders.contains(last)) items.add(last);   // last used first
        for (String f : folders) if (!f.equals(last)) items.add(f);
        items.add("＋ New folder…");
        String[] arr = items.toArray(new String[0]);

        new AlertDialog.Builder(this)
                .setTitle("Save to…")
                .setItems(arr, (d, i) -> {
                    if (i == arr.length - 1) newFolder();
                    else send(arr[i]);
                })
                .setOnCancelListener(d -> finish())
                .show();
    }

    private void newFolder() {
        EditText name = new EditText(this);
        name.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        name.setHint("Folder name");
        FrameLayout box = new FrameLayout(this);
        int pad = (int) (20 * getResources().getDisplayMetrics().density);
        box.setPadding(pad, pad / 2, pad, 0);
        box.addView(name);
        new AlertDialog.Builder(this)
                .setTitle("New folder")
                .setView(box)
                .setPositiveButton("Save", (d, w) -> {
                    String f = name.getText().toString().trim();
                    if (f.isEmpty()) finish(); else send(f);
                })
                .setNegativeButton("Cancel", (d, w) -> finish())
                .setOnCancelListener(d -> finish())
                .show();
    }

    private void send(String folder) {
        Api.prefs(this).edit().putString(Api.KEY_LAST_FOLDER, folder).apply();
        io.execute(() -> {
            String msg;
            try {
                Api.Reply r = api.share(shared, folder);
                if (r.ok()) {
                    msg = r.body;
                } else if (r.code >= 500) {
                    Outbox.add(this, shared, folder);
                    msg = "Server error; will retry later";
                } else {
                    msg = r.code == 401 ? "Wrong token: check the app's settings"
                                        : "Server said " + r.code + ": " + r.body;
                }
            } catch (java.io.IOException e) {
                Outbox.add(this, shared, folder);
                msg = "Will retry: " + Api.explain(e);   // toasts show 2 lines at most
            }
            final String m = msg;
            ui.post(() -> { toast(m); finish(); });
        });
    }

    private void toast(String msg) {
        Toast.makeText(getApplicationContext(), msg, Toast.LENGTH_LONG).show();
    }

    @Override
    protected void onDestroy() {
        io.shutdown();
        super.onDestroy();
    }
}
