package uz.autozapchast.manager;

// scripts/configure-native.mjs yaratadi — qo'lda o'zgartirmang (keyingi `npm run native` qayta yozadi).

import android.net.Uri;
import android.os.Bundle;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import androidx.activity.EdgeToEdge;
import com.getcapacitor.Bridge;
import com.getcapacitor.BridgeActivity;
import com.getcapacitor.BridgeWebViewClient;
import java.util.Map;

public class MainActivity extends BridgeActivity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        EdgeToEdge.enable(this);
        if (bridge != null) {
            bridge.setWebViewClient(new AppWebViewClient(bridge));
        }
    }

    /** Offline sahifani faqat haqiqiy tarmoq xatosida ko'rsatadi (HTTP 4xx/5xx — sayt javobi, odatdagidek ko'rinadi). */
    static class AppWebViewClient extends BridgeWebViewClient {

        private final Bridge appBridge;

        AppWebViewClient(Bridge bridge) {
            super(bridge);
            this.appBridge = bridge;
        }

        @Override
        public void onReceivedHttpError(WebView view, WebResourceRequest request, WebResourceResponse errorResponse) {
            // Capacitor tinglovchilari xabar oladi, lekin errorPath ochilmaydi (so'rov "asosiy freym emas" deb uzatiladi)
            super.onReceivedHttpError(view, new SubFrameRequest(request), errorResponse);
        }

        @Override
        public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
            super.onReceivedError(view, new SubFrameRequest(request), error);
            String errorUrl = appBridge.getErrorUrl();
            if (errorUrl == null || !request.isForMainFrame() || !isLoadFailure(error.getErrorCode())) {
                return;
            }
            String failed = request.getUrl().toString();
            if (failed.startsWith(errorUrl)) {
                return; // offline sahifaning o'zi ochilmasa — qayta-qayta yuklamaymiz
            }
            view.loadUrl(errorUrl + "#" + Uri.encode(failed));
        }

        /**
         * Sahifa yuklanmadi (DNS, ulanish, timeout, SSL, ...). ERROR_UNSUPPORTED_SCHEME (tg:, tel: kabi havolalar —
         * ular tashqi ilovada ochiladi) offline holat emas.
         */
        static boolean isLoadFailure(int code) {
            return code != ERROR_UNSUPPORTED_SCHEME;
        }
    }

    /** So'rovni "asosiy freym emas" qilib ko'rsatadigan o'rovchi (qolgan hamma narsa asl so'rovdan). */
    static class SubFrameRequest implements WebResourceRequest {

        private final WebResourceRequest request;

        SubFrameRequest(WebResourceRequest request) {
            this.request = request;
        }

        @Override
        public Uri getUrl() {
            return request.getUrl();
        }

        @Override
        public boolean isForMainFrame() {
            return false;
        }

        @Override
        public boolean isRedirect() {
            return request.isRedirect();
        }

        @Override
        public boolean hasGesture() {
            return request.hasGesture();
        }

        @Override
        public String getMethod() {
            return request.getMethod();
        }

        @Override
        public Map<String, String> getRequestHeaders() {
            return request.getRequestHeaders();
        }
    }
}
