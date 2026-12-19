/*
 * ChannelStore.java
 *
 * This package's notification channels and channel groups, kept in-process
 * (NotificationManager_Adapter_design_v2 5.8, decision D-1a).  Create / get /
 * delete are real (a created channel is returned by get, a deleted one is not);
 * the store is not persisted, so it is empty again after the process restarts
 * (honest boundary 9.2).  Phase N maps channels onto OH ANS slots (5.9).
 *
 * Update rules follow PreferencesHelper (AOSP 14):
 *   createNotificationChannel on an existing id updates name and description,
 *   sets the group if the existing channel has none, and lowers the importance
 *   only (never raises it) -- the user has locked no fields here;
 *   a channel naming a group that does not exist is rejected;
 *   the default channel cannot be deleted;
 *   deleting a group deletes its channels.
 * Callers always get copies, as they would from a binder round trip.
 */
package adapter.notification;

import android.app.NotificationChannel;
import android.app.NotificationChannelGroup;
import android.app.NotificationManager;
import android.os.Parcel;
import android.os.Parcelable;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;

final class ChannelStore {

    private final LinkedHashMap<String, NotificationChannel> mChannels = new LinkedHashMap<>();
    private final LinkedHashMap<String, NotificationChannelGroup> mGroups = new LinkedHashMap<>();

    synchronized void createChannels(List<NotificationChannel> channels) {
        if (channels == null) return;
        for (NotificationChannel c : channels) {
            if (c == null) continue;
            if (c.getId() == null) throw new IllegalArgumentException("Channel id is null");
            if (c.getGroup() != null && !mGroups.containsKey(c.getGroup())) {
                throw new IllegalArgumentException("NotificationChannelGroup doesn't exist");
            }
            int importance = c.getImportance();
            if (importance < NotificationManager.IMPORTANCE_NONE
                    || importance > NotificationManager.IMPORTANCE_MAX) {
                throw new IllegalArgumentException("Invalid importance level");
            }
            NotificationChannel existing = mChannels.get(c.getId());
            if (existing != null && !existing.isDeleted()) {
                if (c.getName() != null) existing.setName(c.getName().toString());
                existing.setDescription(c.getDescription());
                if (existing.getGroup() == null) existing.setGroup(c.getGroup());
                if (importance < existing.getImportance()) existing.setImportance(importance);
            } else {
                NotificationChannel copy = copy(c, NotificationChannel.CREATOR);
                copy.setDeleted(false);
                mChannels.put(copy.getId(), copy);
            }
        }
    }

    synchronized NotificationChannel getChannel(String id) {
        NotificationChannel c = id == null ? null : mChannels.get(id);
        return c == null || c.isDeleted() ? null : copy(c, NotificationChannel.CREATOR);
    }

    synchronized List<NotificationChannel> getChannels() {
        ArrayList<NotificationChannel> out = new ArrayList<>();
        for (NotificationChannel c : mChannels.values()) {
            if (!c.isDeleted()) out.add(copy(c, NotificationChannel.CREATOR));
        }
        return out;
    }

    synchronized void deleteChannel(String id) {
        if (NotificationChannel.DEFAULT_CHANNEL_ID.equals(id)) {
            throw new IllegalArgumentException("Cannot delete default channel");
        }
        NotificationChannel c = id == null ? null : mChannels.get(id);
        if (c != null) {
            c.setDeleted(true);
            c.setDeletedTimeMs(System.currentTimeMillis());
        }
    }

    synchronized void createGroups(List<NotificationChannelGroup> groups) {
        if (groups == null) return;
        for (NotificationChannelGroup g : groups) {
            if (g == null) continue;
            if (g.getId() == null) throw new IllegalArgumentException("Group id is null");
            NotificationChannelGroup existing = mGroups.get(g.getId());
            if (existing != null) {
                existing.setDescription(g.getDescription());
                // name is final in NotificationChannelGroup: replace, keep blocked state
                NotificationChannelGroup renamed = new NotificationChannelGroup(g.getId(), g.getName());
                renamed.setDescription(g.getDescription());
                renamed.setBlocked(existing.isBlocked());
                mGroups.put(g.getId(), renamed);
            } else {
                NotificationChannelGroup copy = new NotificationChannelGroup(g.getId(), g.getName());
                copy.setDescription(g.getDescription());
                mGroups.put(copy.getId(), copy);
            }
        }
    }

    /** The group populated with its live channels, or null. */
    synchronized NotificationChannelGroup getGroup(String id) {
        NotificationChannelGroup g = id == null ? null : mGroups.get(id);
        return g == null ? null : populated(g);
    }

    synchronized List<NotificationChannelGroup> getGroups() {
        ArrayList<NotificationChannelGroup> out = new ArrayList<>();
        for (NotificationChannelGroup g : mGroups.values()) out.add(populated(g));
        return out;
    }

    synchronized void deleteGroup(String id) {
        if (id == null || mGroups.remove(id) == null) return;
        for (NotificationChannel c : mChannels.values()) {
            if (id.equals(c.getGroup()) && !c.isDeleted()) {
                c.setDeleted(true);
                c.setDeletedTimeMs(System.currentTimeMillis());
            }
        }
    }

    private NotificationChannelGroup populated(NotificationChannelGroup g) {
        NotificationChannelGroup out = new NotificationChannelGroup(g.getId(), g.getName());
        out.setDescription(g.getDescription());
        out.setBlocked(g.isBlocked());
        for (NotificationChannel c : mChannels.values()) {
            if (!c.isDeleted() && g.getId().equals(c.getGroup())) {
                out.addChannel(copy(c, NotificationChannel.CREATOR));
            }
        }
        return out;
    }

    private static <T extends Parcelable> T copy(T in, Parcelable.Creator<T> creator) {
        Parcel p = Parcel.obtain();
        try {
            in.writeToParcel(p, 0);
            p.setDataPosition(0);
            return creator.createFromParcel(p);
        } finally {
            p.recycle();
        }
    }
}
