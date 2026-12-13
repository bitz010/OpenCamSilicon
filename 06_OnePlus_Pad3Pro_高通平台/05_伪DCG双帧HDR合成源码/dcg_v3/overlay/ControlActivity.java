package com.dcg.control;
import java.io.*;import java.security.SecureRandom;
import android.app.*;import android.os.*;import android.content.*;import android.provider.Settings;import android.net.Uri;import android.widget.*;
public class ControlActivity extends Activity {
 private void prepareToken() throws Exception {
  File token=new File(getFilesDir(),"control.token");
  if(token.isFile()&&token.length()==64){byte[] existing=new byte[64];FileInputStream input=new FileInputStream(token);int n=input.read(existing);input.close();if(n==64&&new String(existing,"US-ASCII").matches("[a-f0-9]{64}"))return;}
  byte[] random=new byte[32];new SecureRandom().nextBytes(random);StringBuilder hex=new StringBuilder();for(byte b:random)hex.append(String.format(java.util.Locale.US,"%02x",b&255));
  FileOutputStream output=openFileOutput("control.token",MODE_PRIVATE);try{output.write(hex.toString().getBytes("US-ASCII"));}finally{output.close();}
 }
 @Override public void onCreate(Bundle state){super.onCreate(state);try{prepareToken();}catch(Exception error){Toast.makeText(this,"无法初始化控制凭据",Toast.LENGTH_LONG).show();finish();return;}if(getIntent().getBooleanExtra("prepare_only",false)){finish();return;}LinearLayout box=new LinearLayout(this);box.setOrientation(1);box.setPadding(36,48,36,36);TextView title=new TextView(this);title.setText("DCG 第二路快门\n相机 App 控制第一路 ISO 和快门；悬浮窗调整第二路快门倍率。");title.setTextSize(20);box.addView(title);Button show=new Button(this);show.setText("打开悬浮控制");box.addView(show);show.setOnClickListener(new android.view.View.OnClickListener(){public void onClick(android.view.View v){if(!Settings.canDrawOverlays(ControlActivity.this)){startActivityForResult(new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,Uri.parse("package:"+getPackageName())),1);return;}startService(new Intent(ControlActivity.this,RatioService.class));finish();}});Button stop=new Button(this);stop.setText("关闭悬浮窗");box.addView(stop);stop.setOnClickListener(new android.view.View.OnClickListener(){public void onClick(android.view.View v){stopService(new Intent(ControlActivity.this,RatioService.class));finish();}});setContentView(box);if(getIntent().getBooleanExtra("start_overlay",false)&&Settings.canDrawOverlays(this)){startService(new Intent(this,RatioService.class));finish();}}
}
