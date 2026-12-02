package studio.stratlab.app;

/**
 * Notification delegation: the website's push notifications (public/sw.js, Web Push) are shown by the app, with the app's own
 * notification permission and icon, instead of by the browser. Nothing to add; the base class does the work.
 */
public class DelegationService extends com.google.androidbrowserhelper.trusted.DelegationService {
}
