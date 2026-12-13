package com.dcg.control;
// UI-thread-only field queue. A reply acknowledges only the revisions it sent.
final class PendingControls {
 private static final int RATIO=1,MODE=2,MANUAL=3;
 static final class Action {final String command;final int field;final long revision,modeRevision;Action(String c,int f,long r,long m){command=c;field=f;revision=r;modeRevision=m;}}
 private boolean busy=false;
 private String ratioValue=null,modeValue=null;private Long manualNs=null;private long ratioRevision=0,modeRevision=0,manualRevision=0;
 void ratio(String value){if(!value.matches("(0|[1-9][0-9]*)(\\.[0-9]{1,6})?")||value.length()>10||Double.parseDouble(value)<.1||Double.parseDouble(value)>10)throw new IllegalArgumentException("Invalid ratio");ratioValue=value;ratioRevision++;}
 void mode(String value,Long ns){if(!value.equals("ratio")&&!value.equals("manual")&&!value.equals("max"))throw new IllegalArgumentException("Invalid mode");if(ns!=null&&(!value.equals("manual")||ns<1||ns>1000000000L))throw new IllegalArgumentException("Invalid manual shutter");modeValue=value;modeRevision++;if(ns!=null){manualNs=ns;manualRevision++;}}
 boolean isBusy(){return busy;}
 boolean beginPoll(){if(busy)return false;busy=true;return true;}
 Action beginWrite(){if(busy)return null;Action action=next();if(action!=null)busy=true;return action;}
 void complete(Action action,boolean success){if(success)acknowledge(action);busy=false;}
 boolean hasPending(){return ratioValue!=null||modeValue!=null||manualNs!=null;}
 Action next(){if(ratioValue!=null)return new Action("ratio "+ratioValue,RATIO,ratioRevision,0);if(manualNs!=null)return new Action("mode manual "+manualNs,MANUAL,manualRevision,"manual".equals(modeValue)?modeRevision:0);if(modeValue!=null)return new Action("mode "+modeValue,MODE,modeRevision,0);return null;}
 void acknowledge(Action action){if(action==null)return;if(action.field==RATIO){if(action.revision==ratioRevision)ratioValue=null;}else if(action.field==MODE){if(action.revision==modeRevision)modeValue=null;}else {if(action.revision==manualRevision)manualNs=null;if(action.modeRevision!=0&&action.modeRevision==modeRevision&&"manual".equals(modeValue))modeValue=null;}}
}
