package com.nomad.app;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.KeyEvent;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.PermissionRequest;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.ProgressBar;
import android.widget.Toast;

/**
 * NOMAD 的原生外壳：一个全屏 WebView，加载线上应用。
 * 没有浏览器地址栏，外观与普通 App 一致。
 */
public class MainActivity extends Activity {

    // ===== 可配置：改成你自己的部署地址即可 =====
    // HOME_URL 是应用打开时加载的入口地址。URL 里的 sharecode 只是发布平台给
    // 应用入口的分享码，不是数据密码：每位安装者首次打开时会在自己手机上生成
    // 一个随机空间码（sid），数据按 sid 存在服务端各自独立，互不干扰。
    // 如果你想完全自主，把自己的服务器地址填进来，重新构建 APK 即可。
    private static final String HOME_URL =
            "https://nomad-info-assistant.app.workbuddy.host/?sharecode=PAJSWASKS5";
    // 与 HOME_URL 的域名保持一致：站内链接留在 App 内打开，站外链接交给系统浏览器。
    private static final String APP_HOST = "nomad-info-assistant.app.workbuddy.host";
    private static final int REQ_NOTIFY = 1001;

    private WebView web;
    private ProgressBar progress;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        // 沉浸式状态栏：状态栏与应用标题栏同色，视觉上连成一体
        Window window = getWindow();
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.LOLLIPOP) {
            window.setStatusBarColor(0xFF2F6FED);
        }

        progress = new ProgressBar(this);
        progress.setIndeterminate(false);
        progress.setMax(100);

        web = new WebView(this);
        configureWebView(web);

        // 简单布局：WebView 占满 + 顶部细进度条
        android.widget.LinearLayout root = new android.widget.LinearLayout(this);
        root.setOrientation(android.widget.LinearLayout.VERTICAL);
        root.addView(progress, new android.widget.LinearLayout.LayoutParams(
                android.widget.LinearLayout.LayoutParams.MATCH_PARENT, 6));
        root.addView(web, new android.widget.LinearLayout.LayoutParams(
                android.widget.LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));
        setContentView(root);

        // Android 13+ 通知权限
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            if (checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                    != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, REQ_NOTIFY);
            }
        }

        String url = HOME_URL;
        if (savedInstanceState != null) {
            String saved = savedInstanceState.getString("url");
            if (saved != null && !saved.isEmpty()) url = saved;
        }
        web.loadUrl(url);
    }

    private void configureWebView(WebView w) {
        WebSettings s = w.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);        // localStorage：空间码/翻译缓存/密钥都靠它
        s.setDatabaseEnabled(true);
        s.setAllowContentAccess(true);
        s.setAllowFileAccess(true);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setDisplayZoomControls(false);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);
        s.setMediaPlaybackRequiresUserGesture(false);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.LOLLIPOP) {
            s.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        }
        // 用一个正常的移动端标识，避免被站点当成机器人
        s.setUserAgentString(s.getUserAgentString() + " NOMADApp/3.0");

        CookieManager cm = CookieManager.getInstance();
        cm.setAcceptCookie(true);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.LOLLIPOP) {
            cm.setAcceptThirdPartyCookies(w, true);
        }

        w.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                return handleUrl(req.getUrl().toString());
            }

            @SuppressWarnings("deprecation")
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, String url) {
                return handleUrl(url);
            }

            @Override
            public void onPageStarted(WebView view, String url, Bitmap favicon) {
                progress.setProgress(0);
                progress.setVisibility(View.VISIBLE);
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                progress.setProgress(100);
                progress.setVisibility(View.GONE);
            }

            @Override
            public void onReceivedError(WebView view, int errorCode, String desc, String failingUrl) {
                if (failingUrl != null && failingUrl.equals(HOME_URL)) {
                    Toast.makeText(MainActivity.this, "网络异常，请检查联网后重试", Toast.LENGTH_LONG).show();
                }
            }
        });

        w.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onProgressChanged(WebView view, int newProgress) {
                progress.setProgress(newProgress);
                if (newProgress >= 100) progress.setVisibility(View.GONE);
            }

            @Override
            public void onPermissionRequest(final PermissionRequest request) {
                // 站点申请通知等权限时直接授予（仅 Web 权限，系统权限仍走系统弹窗）
                runOnUiThread(new Runnable() {
                    @Override public void run() {
                        try { request.grant(request.getResources()); }
                        catch (Exception ignored) {}
                    }
                });
            }
        });

        // 焦点，保证输入框可用
        w.setFocusable(true);
        w.setFocusableInTouchMode(true);
        w.requestFocus();
    }

    /** 站内链接留在 WebView；站外链接（论文/原文/网站）交给系统浏览器 */
    private boolean handleUrl(String url) {
        if (url == null) return true;
        Uri uri = Uri.parse(url);
        String host = uri.getHost();
        if (host != null && host.equals(APP_HOST)) {
            return false; // 站内：WebView 自己加载
        }
        try {
            Intent i = new Intent(Intent.ACTION_VIEW, uri);
            startActivity(i);
        } catch (Exception e) {
            Toast.makeText(this, "无法打开该链接", Toast.LENGTH_SHORT).show();
        }
        return true; // 已交给系统浏览器，WebView 不加载
    }

    /** 返回键：优先在 WebView 里回退历史（与前端的页面栈配合），到头才退出 */
    @Override
    public boolean onKeyDown(int keyCode, KeyEvent event) {
        if (keyCode == KeyEvent.KEYCODE_BACK) {
            if (web.canGoBack()) {
                web.goBack();
                return true;
            }
        }
        return super.onKeyDown(keyCode, event);
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        if (web != null) outState.putString("url", web.getUrl());
    }

    @Override
    protected void onDestroy() {
        if (web != null) {
            web.destroy();
        }
        super.onDestroy();
    }
}
