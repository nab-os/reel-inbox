package io.github.nabos.reelinbox;

import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;

/**
 * Shares that couldn't be sent (no network, server down) wait here and are
 * re-sent by the system once a network is available, even after a reboot.
 */
public class Outbox extends JobService {
    private static final String KEY = "outbox";
    private static final int JOB_ID = 1;

    static synchronized void add(Context c, String text, String folder) {
        JSONArray a = load(c);
        try {
            a.put(new JSONObject().put("text", text).put("folder", folder));
        } catch (JSONException e) {
            return;
        }
        save(c, a);
        schedule(c);
    }

    static synchronized int size(Context c) {
        return load(c).length();
    }

    static void schedule(Context c) {
        try {
            JobScheduler js = c.getSystemService(JobScheduler.class);
            js.schedule(new JobInfo.Builder(JOB_ID, new ComponentName(c, Outbox.class))
                    .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                    .setBackoffCriteria(60_000, JobInfo.BACKOFF_POLICY_EXPONENTIAL)
                    .setPersisted(true)
                    .build());
        } catch (RuntimeException e) {
            // Never lose the share over this: it stays queued and is retried
            // the next time the app is opened.
            android.util.Log.w("ReelInbox", "could not schedule retry", e);
        }
    }

    @Override
    public boolean onStartJob(JobParameters params) {
        new Thread(() -> jobFinished(params, !flush(this))).start();
        return true;  // work continues on the thread
    }

    @Override
    public boolean onStopJob(JobParameters params) {
        return true;  // interrupted: try again later
    }

    /** Send what's waiting. Returns true when nothing is left to retry. */
    static boolean flush(Context c) {
        Api api = Api.fromPrefs(c);
        if (api == null) return true;
        while (true) {
            JSONObject next;
            synchronized (Outbox.class) {
                JSONArray a = load(c);
                if (a.length() == 0) return true;
                next = a.optJSONObject(0);
            }
            try {
                Api.Reply r = api.share(next.optString("text"), next.optString("folder"));
                // 5xx: server trouble; 401: wrong token, fixable in settings. Keep both.
                // Other 2xx/4xx: done, or will never work as is.
                if (r.code >= 500 || r.code == 401) return false;
            } catch (IOException e) {
                return false;
            }
            synchronized (Outbox.class) {
                JSONArray a = load(c);
                a.remove(0);
                save(c, a);
            }
        }
    }

    private static JSONArray load(Context c) {
        try {
            return new JSONArray(prefs(c).getString(KEY, "[]"));
        } catch (JSONException e) {
            return new JSONArray();
        }
    }

    private static void save(Context c, JSONArray a) {
        prefs(c).edit().putString(KEY, a.toString()).apply();
    }

    private static SharedPreferences prefs(Context c) {
        return Api.prefs(c);
    }
}
