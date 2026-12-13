package com.dcg.validation;

import android.app.Activity;
import android.os.*;
import android.graphics.ImageFormat;
import android.hardware.camera2.*;
import android.hardware.camera2.params.StreamConfigurationMap;
import android.media.*;
import android.util.*;
import android.view.Surface;
import android.widget.TextView;
import java.io.*;
import java.nio.ByteBuffer;
import java.util.*;

/** Diagnostic consumer only. No image fusion, provider modification, or synthetic frames. */
public class ProbeActivity extends Activity {
    HandlerThread thread; Handler handler; TextView text;
    CameraDevice camera; CameraCaptureSession session; ImageReader reader,previewReader;
    int images=0, results=0, failures=0; boolean stopped=false, raw,started=false;
    final Set<Long> timestamps=new HashSet<>(), resultTimestamps=new HashSet<>();
    FileOutputStream evidence; String cameraId; long exposure; int iso;
    long lastUiUpdate=0;
    void report(final String s) {
        Log.i("DCG_PROBE",s);
        try { evidence.write((s+"\n").getBytes("UTF-8")); evidence.flush(); } catch(Exception ignored){}
        long now=SystemClock.elapsedRealtime();
        if(now-lastUiUpdate>=250||s.startsWith("FINAL ")||s.contains("_ERROR")){lastUiUpdate=now;final String summary="Diagnostic Camera2 consumer; no fusion\nimages="+images+" results="+results+" failures="+failures+"\n"+s;runOnUiThread(new Runnable(){public void run(){text.setText(summary);}}); }
    }
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON); text=new TextView(this);text.setText("Diagnostic Camera2 consumer; no fusion\n");setContentView(text);
        cameraId=getIntent().getStringExtra("camera");if(cameraId==null)cameraId="0";
        raw=getIntent().getBooleanExtra("raw",false);iso=getIntent().getIntExtra("iso",100);
        exposure=getIntent().getLongExtra("exposure_ns",1000000L);
        try { evidence=new FileOutputStream(new File(getFilesDir(),"probe.txt")); }catch(Exception e){throw new RuntimeException(e);}
        thread=new HandlerThread("Camera2Probe");thread.start();handler=new Handler(thread.getLooper());

    }
    @Override public void onWindowFocusChanged(boolean focused){
        super.onWindowFocusChanged(focused);
        if(focused&&!started&&handler!=null){started=true;
            handler.post(new Runnable(){public void run(){start();}});
            handler.postDelayed(new Runnable(){public void run(){stop("deadline");}},getIntent().getLongExtra("timeout_ms",30000));
        }
    }
    void start() {
        try {
            CameraManager manager=(CameraManager)getSystemService(CAMERA_SERVICE);
            report("camera_ids="+Arrays.toString(manager.getCameraIdList())+" requested="+cameraId+" raw="+raw);
            CameraCharacteristics c=manager.getCameraCharacteristics(cameraId);
            StreamConfigurationMap map=c.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
            for(int f:new int[]{ImageFormat.RAW_SENSOR,ImageFormat.RAW10,ImageFormat.RAW12}){
                Size[] modes=map.getOutputSizes(f);
                Size[] slow=map.getHighResolutionOutputSizes(f);if(slow!=null)for(Size mode:slow)report("RAW_HIGH_RES format="+f+" size="+mode+" min_ns="+map.getOutputMinFrameDuration(f,mode));
                if(modes!=null)for(Size mode:modes)report("RAW_MODE format="+f+" size="+mode+" min_ns="+map.getOutputMinFrameDuration(f,mode)+" stall_ns="+map.getOutputStallDuration(f,mode));
            }
            try{for(Size mode:map.getHighSpeedVideoSizes())report("HIGH_SPEED_VIDEO size="+mode+" fps="+Arrays.toString(map.getHighSpeedVideoFpsRangesFor(mode)));}catch(Exception e){report("HIGH_SPEED_UNAVAILABLE "+e);}
            report("TIMESTAMP_SOURCE="+c.get(CameraCharacteristics.SENSOR_INFO_TIMESTAMP_SOURCE));
            report("ACTIVE_ARRAY="+c.get(CameraCharacteristics.SENSOR_INFO_ACTIVE_ARRAY_SIZE)+" pixel_array="+c.get(CameraCharacteristics.SENSOR_INFO_PIXEL_ARRAY_SIZE)+" ae_fps="+Arrays.toString(c.get(CameraCharacteristics.CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES)));
            if(getIntent().getBooleanExtra("list_only",false)){stop("characteristics only");return;}
            report("CAPABILITIES="+Arrays.toString(c.get(CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES))+" HARDWARE_LEVEL="+c.get(CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL));
            int format=raw?ImageFormat.RAW_SENSOR:ImageFormat.YUV_420_888;
            Size[] sizes=map.getOutputSizes(format);if(sizes==null||sizes.length==0){sizes=map.getHighResolutionOutputSizes(format);report("USING_HIGH_RES_LIST="+format);}if(sizes==null||sizes.length==0)throw new Exception("format unavailable "+format);
            Size size=sizes[0];for(Size s:sizes)if((raw && (long)s.getWidth()*s.getHeight()>(long)size.getWidth()*size.getHeight())||(!raw&&s.getWidth()==640&&s.getHeight()==480))size=s;
            int width=getIntent().getIntExtra("width",0),height=getIntent().getIntExtra("height",0);
            if(width>0){size=null;for(Size s:sizes)if(s.getWidth()==width&&s.getHeight()==height)size=s;if(size==null)throw new Exception("requested size unavailable: "+width+"x"+height);}
            report("format="+format+" size="+size+" black="+c.get(CameraCharacteristics.SENSOR_BLACK_LEVEL_PATTERN)+" white="+c.get(CameraCharacteristics.SENSOR_INFO_WHITE_LEVEL));
            reader=ImageReader.newInstance(size.getWidth(),size.getHeight(),format,4);
            reader.setOnImageAvailableListener(new ImageReader.OnImageAvailableListener(){public void onImageAvailable(ImageReader r){
                try(Image image=r.acquireNextImage()) {
                    if(image==null)return;
                    ++images;timestamps.add(image.getTimestamp());
                    Image.Plane p=image.getPlanes()[0];
                    report("IMAGE index="+images+" ts="+image.getTimestamp()+" row_stride="+p.getRowStride()+" pixel_stride="+p.getPixelStride()+" bytes="+p.getBuffer().remaining()+" arrival_ns="+SystemClock.elapsedRealtimeNanos());
                    if(raw&&images<=2){ByteBuffer b=p.getBuffer();byte[] data=new byte[b.remaining()];b.get(data);String name=images==1?"first.raw16":"second.raw16";try(FileOutputStream out=new FileOutputStream(new File(getFilesDir(),name))){out.write(data);}report("SAVED "+name+" ts="+image.getTimestamp());}
                    check();
                }catch(Exception e){report("IMAGE_ERROR "+e);}
            }},handler);
            manager.openCamera(cameraId,new CameraDevice.StateCallback(){
                public void onOpened(CameraDevice d){camera=d;configure();}
                public void onDisconnected(CameraDevice d){report("DISCONNECTED");stop("disconnect");}
                public void onError(CameraDevice d,int error){report("DEVICE_ERROR "+error);stop("error");}
            },handler);
        }catch(Exception e){report("START_ERROR "+e);stop("start error");}
    }
    void configure(){
        if(raw&&getIntent().getBooleanExtra("preview",false)){
            previewReader=ImageReader.newInstance(640,480,ImageFormat.YUV_420_888,4);
            previewReader.setOnImageAvailableListener(new ImageReader.OnImageAvailableListener(){public void onImageAvailable(ImageReader r){try(Image image=r.acquireNextImage()){if(image!=null)report("PREVIEW ts="+image.getTimestamp()+" arrival_ns="+SystemClock.elapsedRealtimeNanos());}catch(Exception e){report("PREVIEW_ERROR "+e);}}},handler);
            report("PREVIEW_STREAM=640x480 YUV");
        }
        try {
            camera.createCaptureSession(previewReader==null?Collections.singletonList(reader.getSurface()):Arrays.asList(reader.getSurface(),previewReader.getSurface()),new CameraCaptureSession.StateCallback(){
                public void onConfigured(CameraCaptureSession s){session=s;submit();}
                public void onConfigureFailed(CameraCaptureSession s){report("CONFIGURE_FAILED");stop("config error");}
            },handler);
        }catch(Exception e){report("CONFIGURE_ERROR "+e);stop("config error");}
    }
    void submit(){
        try {
            int template=getIntent().getIntExtra("template",raw?CameraDevice.TEMPLATE_STILL_CAPTURE:CameraDevice.TEMPLATE_PREVIEW);
            CaptureRequest.Builder b=camera.createCaptureRequest(template);
            report("TEMPLATE="+template);
            b.addTarget(reader.getSurface());if(previewReader!=null)b.addTarget(previewReader.getSurface());
            boolean automatic=getIntent().getBooleanExtra("auto",!raw);
            b.set(CaptureRequest.CONTROL_AE_MODE,automatic?CaptureRequest.CONTROL_AE_MODE_ON:CaptureRequest.CONTROL_AE_MODE_OFF);
            int fps=getIntent().getIntExtra("ae_fps",0);if(fps>0)b.set(CaptureRequest.CONTROL_AE_TARGET_FPS_RANGE,new Range<Integer>(fps,fps));
            long duration=getIntent().getLongExtra("duration_ns",33333333L);
            if(raw){b.set(CaptureRequest.SENSOR_SENSITIVITY,iso);b.set(CaptureRequest.SENSOR_EXPOSURE_TIME,exposure);b.set(CaptureRequest.SENSOR_FRAME_DURATION,duration);}
            report("SUBMIT iso="+iso+" ns="+exposure+" duration_ns="+duration+" manual="+(!automatic));
            CameraCaptureSession.CaptureCallback cb=new CameraCaptureSession.CaptureCallback(){
                public void onCaptureStarted(CameraCaptureSession s,CaptureRequest r,long ts,long frame){report("SHUTTER frame="+frame+" ts="+ts);}
                public void onCaptureCompleted(CameraCaptureSession s,CaptureRequest r,TotalCaptureResult result){
                    ++results;Long ts=result.get(CaptureResult.SENSOR_TIMESTAMP);if(ts!=null)resultTimestamps.add(ts);
                    report("RESULT frame="+result.getFrameNumber()+" ts="+ts+" phase="+r.getTag()+" iso="+result.get(CaptureResult.SENSOR_SENSITIVITY)+" exposure_ns="+result.get(CaptureResult.SENSOR_EXPOSURE_TIME)+" duration_ns="+result.get(CaptureResult.SENSOR_FRAME_DURATION)+" arrival_ns="+SystemClock.elapsedRealtimeNanos());check();
                }
                public void onCaptureFailed(CameraCaptureSession s,CaptureRequest r,CaptureFailure f){++failures;report("FAILED frame="+f.getFrameNumber()+" reason="+f.getReason());}
            };
            // Single still request exercises the project's first acceptance target.
            if(raw&&getIntent().getBooleanExtra("alternating",false)){
                b.setTag("low");CaptureRequest low=b.build();
                b.set(CaptureRequest.SENSOR_SENSITIVITY,getIntent().getIntExtra("iso_high",1600));
                b.set(CaptureRequest.SENSOR_EXPOSURE_TIME,exposure*getIntent().getIntExtra("ratio",4));
                b.setTag("high");CaptureRequest high=b.build();
                session.setRepeatingBurst(Arrays.asList(low,high),cb,handler);
            }else if(raw&&getIntent().getIntExtra("frames",1)==1)session.capture(b.build(),cb,handler);else session.setRepeatingRequest(b.build(),cb,handler);
        }catch(Exception e){report("SUBMIT_ERROR "+e);stop("submit error");}
    }
    void check(){int target=getIntent().getIntExtra("frames",raw?1:10);if(images>=target&&results>=target)stop("target reached");}
    void stop(String reason){
        if(stopped)return;stopped=true;
        Set<Long> matched=new HashSet<>(timestamps);matched.retainAll(resultTimestamps);
        report("FINAL reason="+reason+" images="+images+" results="+results+" matching_timestamps="+matched.size()+" failures="+failures);
        if(session!=null){session.close();session=null;}if(camera!=null){camera.close();camera=null;}
        if(reader!=null){reader.close();reader=null;}
        if(previewReader!=null){previewReader.close();previewReader=null;}
    }
    @Override public void onDestroy(){if(handler!=null)handler.post(new Runnable(){public void run(){stop("destroy");}});super.onDestroy();}
}
