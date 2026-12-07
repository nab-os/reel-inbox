package io.github.nabos.reelinbox;

import android.app.Activity;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Server address and token, a connection test, and the latest jobs. */
public class SettingsActivity extends Activity {
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private final Handler ui = new Handler(Looper.getMainLooper());
    private EditText server, token;
    private TextView status;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        int pad = (int) (16 * getResources().getDisplayMetrics().density);

        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        // Android 15+ draws apps edge to edge: pad by the real status/navigation
        // bar sizes so nothing hides under them.
        col.setOnApplyWindowInsetsListener((v, insets) -> {
            v.setPadding(pad, insets.getSystemWindowInsetTop() + pad,
                         pad, insets.getSystemWindowInsetBottom() + pad);
            return insets;
        });

        TextView title = new TextView(this);
        title.setText("Reel Inbox");
        title.setTextSize(26);
        col.addView(title);

        TextView hint = new TextView(this);
        hint.setText("In Instagram, TikTok or YouTube: Share → Save reel.");
        hint.setPadding(0, pad / 2, 0, pad);
        col.addView(hint);

        server = field(col, "Server", InputType.TYPE_TEXT_VARIATION_URI);
        token = field(col, "Token", InputType.TYPE_TEXT_VARIATION_PASSWORD);
        server.setText(Api.prefs(this).getString(Api.KEY_SERVER, Api.DEFAULT_SERVER));
        token.setText(Api.prefs(this).getString(Api.KEY_TOKEN, ""));

        Button save = new Button(this);
        save.setText("Save and test");
        save.setOnClickListener(v -> saveAndTest());
        col.addView(save);

        status = new TextView(this);
        status.setPadding(0, pad, 0, 0);
        status.setTextIsSelectable(true);
        col.addView(status);

        ScrollView scroll = new ScrollView(this);
        scroll.addView(col);
        setContentView(scroll);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (Api.fromPrefs(this) != null) refresh();
    }

    private EditText field(LinearLayout parent, String label, int variation) {
        TextView l = new TextView(this);
        l.setText(label);
        parent.addView(l);
        EditText e = new EditText(this);
        e.setSingleLine(true);
        e.setInputType(InputType.TYPE_CLASS_TEXT | variation);
        parent.addView(e, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        return e;
    }

    private void saveAndTest() {
        Api.prefs(this).edit()
                .putString(Api.KEY_SERVER, server.getText().toString().trim())
                .putString(Api.KEY_TOKEN, token.getText().toString().trim())
                .apply();
        refresh();
    }

    /** Check the connection and token, then list folders and recent jobs. */
    private void refresh() {
        Api api = Api.fromPrefs(this);
        if (api == null) { status.setText("Enter the server and token."); return; }
        status.setText("Connecting…");
        io.execute(() -> {
            StringBuilder out = new StringBuilder();
            try {
                Outbox.flush(this);   // opening the app is a good moment to retry
                Api.Reply h = api.health();
                if (!h.ok()) throw new Exception("server answered " + h.code);
                List<String> folders = api.folders();   // also checks the token
                Api.cacheFolders(this, folders);
                out.append("✓ Connected\n\nFolders: ")
                   .append(folders.isEmpty() ? "(none yet)" : String.join(", ", folders))
                   .append("\n\nRecent:\n");
                JSONArray jobs = new JSONArray(api.jobs().body);
                for (int i = 0; i < Math.min(jobs.length(), 15); i++) {
                    JSONObject j = jobs.getJSONObject(i);
                    String mark = switch (j.getString("status")) {
                        case "done" -> "✓";
                        case "failed" -> "✗";
                        default -> "…";
                    };
                    out.append(mark).append(' ').append(j.getString("folder")).append("  ")
                       .append(j.getString("url").replaceFirst("^https?://(www\\.)?", ""));
                    if (j.getString("status").equals("failed"))
                        out.append("\n   ").append(j.getString("result"));
                    out.append('\n');
                }
            } catch (java.io.IOException e) {
                String m = String.valueOf(e.getMessage());
                out.append(m.contains("401") ? "✗ Wrong token" : "✗ " + Api.explain(e));
            } catch (Exception e) {
                out.append("✗ ").append(Api.explain(e));
            }
            int waiting = Outbox.size(this);
            if (waiting > 0)
                out.insert(0, "⏳ " + waiting + " share(s) waiting to be sent\n\n");
            ui.post(() -> status.setText(out.toString()));
        });
    }

    @Override
    protected void onDestroy() {
        io.shutdown();
        super.onDestroy();
    }
}
