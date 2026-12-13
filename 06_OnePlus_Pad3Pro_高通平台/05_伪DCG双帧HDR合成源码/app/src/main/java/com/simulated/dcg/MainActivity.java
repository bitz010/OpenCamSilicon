package com.simulated.dcg;

import android.app.Activity;
import android.graphics.SurfaceTexture;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.view.TextureView;
import android.view.View;
import android.widget.Button;
import android.widget.ScrollView;
import android.widget.TextView;

public class MainActivity extends Activity {
    private static final String TAG = "DCG_MainActivity";

    private TextureView previewTexture;
    private TextView txtOverlay;
    private TextView txtLog;
    private ScrollView logScroll;

    private Button btnHwProbe;
    private Button btnStreamBench;
    private Button btnIsoBench;
    private Button btnVulkanBench;
    private Button btnSaveRaw;

    private DcgBenchmarkRunner runner;
    private final Handler mainHandler = new Handler(Looper.getMainLooper());

    static {
        try {
            System.loadLibrary("dcg_engine");
            Log.i(TAG, "Native libdcg_engine loaded successfully.");
        } catch (UnsatisfiedLinkError e) {
            Log.w(TAG, "Native library not yet bundled: " + e.getMessage());
        }
    }

    public static native String runVulkanFusionBenchmark(int width, int height, int iterations);

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        previewTexture = (TextureView) findViewById(R.id.preview_texture);
        txtOverlay = (TextView) findViewById(R.id.preview_overlay);
        txtLog = (TextView) findViewById(R.id.txt_log);
        logScroll = (ScrollView) findViewById(R.id.log_scroll);

        btnHwProbe = (Button) findViewById(R.id.btn_hw_probe);
        btnStreamBench = (Button) findViewById(R.id.btn_stream_bench);
        btnIsoBench = (Button) findViewById(R.id.btn_iso_bench);
        btnVulkanBench = (Button) findViewById(R.id.btn_vulkan_bench);
        btnSaveRaw = (Button) findViewById(R.id.btn_save_raw);

        runner = new DcgBenchmarkRunner(this, new DcgBenchmarkRunner.LogCallback() {
            @Override
            public void onLog(final String message) {
                mainHandler.post(new Runnable() {
                    @Override
                    public void run() {
                        txtLog.append(message + "\n");
                        logScroll.fullScroll(ScrollView.FOCUS_DOWN);
                        Log.i("DCG_BENCH", message);
                    }
                });
            }

            @Override
            public void onProgress(final String status) {
                mainHandler.post(new Runnable() {
                    @Override
                    public void run() {
                        txtOverlay.setText("OnePlus Pad 3 Pro (SC1320CS)\n" + status);
                    }
                });
            }
        });

        runner.startBackgroundThread();

        previewTexture.setSurfaceTextureListener(new TextureView.SurfaceTextureListener() {
            @Override
            public void onSurfaceTextureAvailable(SurfaceTexture surface, int width, int height) {
                runner.openCamera(surface, new Runnable() {
                    @Override
                    public void run() {
                        mainHandler.post(new Runnable() {
                            @Override
                            public void run() {
                                txtOverlay.setText("OnePlus Pad 3 Pro (SC1320CS)\nStatus: Camera Streaming (RAW10 4160x3120)");
                            }
                        });
                    }
                });
            }

            @Override
            public void onSurfaceTextureSizeChanged(SurfaceTexture surface, int width, int height) {}

            @Override
            public boolean onSurfaceTextureDestroyed(SurfaceTexture surface) {
                runner.closeCamera();
                return true;
            }

            @Override
            public void onSurfaceTextureUpdated(SurfaceTexture surface) {}
        });

        btnHwProbe.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                txtLog.setText("");
                runner.probeHardwareCapabilities();
            }
        });

        btnStreamBench.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                txtLog.setText("");
                runner.runZeroStallStreamingBenchmark(60);
            }
        });

        btnIsoBench.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                txtLog.setText("");
                runner.runIsoSwitchBenchmark(10);
            }
        });

        btnSaveRaw.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                runner.captureDualRawPair();
            }
        });

        btnVulkanBench.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                txtLog.append("\nStarting Vulkan Compute Shader RAW Fusion Benchmark...\n");
                new Thread(new Runnable() {
                    @Override
                    public void run() {
                        try {
                            final String result = runVulkanFusionBenchmark(4160, 3120, 20);
                            mainHandler.post(new Runnable() {
                                @Override
                                public void run() {
                                    txtLog.append(result + "\n");
                                    logScroll.fullScroll(ScrollView.FOCUS_DOWN);
                                }
                            });
                        } catch (final Throwable t) {
                            mainHandler.post(new Runnable() {
                                @Override
                                public void run() {
                                    txtLog.append("Vulkan test notice: " + t.getMessage() + "\n");
                                }
                            });
                        }
                    }
                }).start();
            }
        });
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        if (runner != null) {
            runner.closeCamera();
            runner.stopBackgroundThread();
        }
    }
}
