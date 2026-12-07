package io.github.nabos.reelinbox;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

/** Talks to the reel-inbox server. All methods block: call them off the UI thread. */
final class Api {
    static final String PREFS = "settings";
    static final String KEY_SERVER = "server";
    static final String KEY_TOKEN = "token";
    static final String KEY_FOLDERS = "folders";       // cached, for when the server is slow
    static final String KEY_LAST_FOLDER = "last_folder";
    static final String DEFAULT_SERVER = "https://reels.glargh.fr";

    /** An HTTP answer: status code and body. */
    static final class Reply {
        final int code;
        final String body;
        Reply(int code, String body) { this.code = code; this.body = body; }
        boolean ok() { return code >= 200 && code < 300; }
    }

    private final String server;
    private final String token;

    Api(String server, String token) {
        this.server = server.replaceAll("/+$", "");
        this.token = token;
    }

    static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    /** Null if the app isn't configured yet. */
    static Api fromPrefs(Context c) {
        SharedPreferences p = prefs(c);
        String server = p.getString(KEY_SERVER, DEFAULT_SERVER);
        String token = p.getString(KEY_TOKEN, "");
        if (server.isEmpty() || token.isEmpty()) return null;
        return new Api(server, token);
    }

    Reply health() throws IOException {
        return request("GET", "/health", null, false);
    }

    Reply share(String text, String folder) throws IOException {
        String form = "text=" + enc(text) + "&folder=" + enc(folder);
        return request("POST", "/share", form, false);
    }

    /** Folder names under the server's Reels root. */
    List<String> folders() throws IOException {
        Reply r = request("GET", "/folders", null, true);
        if (!r.ok()) throw new IOException("HTTP " + r.code + ": " + r.body);
        List<String> out = new ArrayList<>();
        try {
            JSONArray a = new JSONArray(r.body);
            for (int i = 0; i < a.length(); i++) out.add(a.getString(i));
        } catch (org.json.JSONException e) {
            throw new IOException("unexpected answer: " + r.body);
        }
        return out;
    }

    /** Recent jobs as JSON (array of {id, url, folder, status, attempts, result}). */
    Reply jobs() throws IOException {
        return request("GET", "/jobs", null, true);
    }

    private Reply request(String method, String path, String form, boolean json) throws IOException {
        HttpURLConnection c = (HttpURLConnection) new URL(server + path).openConnection();
        try {
            c.setRequestMethod(method);
            c.setConnectTimeout(8000);
            c.setReadTimeout(15000);
            c.setRequestProperty("Authorization", "Bearer " + token);
            c.setRequestProperty("Accept", json ? "application/json" : "text/plain");
            if (form != null) {
                byte[] body = form.getBytes(StandardCharsets.UTF_8);
                c.setDoOutput(true);
                c.setRequestProperty("Content-Type", "application/x-www-form-urlencoded");
                c.setFixedLengthStreamingMode(body.length);
                try (OutputStream os = c.getOutputStream()) { os.write(body); }
            }
            int code = c.getResponseCode();
            InputStream is = code >= 400 ? c.getErrorStream() : c.getInputStream();
            return new Reply(code, is == null ? "" : read(is).trim());
        } finally {
            c.disconnect();
        }
    }

    private static String read(InputStream is) throws IOException {
        try (InputStream in = is; ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            byte[] buf = new byte[4096];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            return out.toString(StandardCharsets.UTF_8.name());
        }
    }

    /** A short, human explanation of a network failure. */
    static String explain(Exception e) {
        if (e instanceof java.net.UnknownHostException) return "no network or unknown server";
        if (e instanceof java.net.SocketTimeoutException) return "server too slow to answer";
        if (e instanceof java.net.ConnectException) return "server unreachable";
        if (e instanceof javax.net.ssl.SSLException) return "secure connection failed (wrong address?)";
        String m = e.getMessage();
        return m == null ? e.getClass().getSimpleName() : m;
    }

    private static String enc(String s) {
        return URLEncoder.encode(s, StandardCharsets.UTF_8);
    }

    // --- folder cache ------------------------------------------------------------

    static List<String> cachedFolders(Context c) {
        Set<String> s = prefs(c).getStringSet(KEY_FOLDERS, null);
        List<String> out = new ArrayList<>(s == null ? Set.of("Inbox") : s);
        java.util.Collections.sort(out, String.CASE_INSENSITIVE_ORDER);
        return out;
    }

    static void cacheFolders(Context c, List<String> folders) {
        prefs(c).edit().putStringSet(KEY_FOLDERS, new LinkedHashSet<>(folders)).apply();
    }
}
