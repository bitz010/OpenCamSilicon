package com.dcg.control;
import java.util.*;
public class PendingControlsTest {
 public static void main(String[] args){
  PendingControls pending=new PendingControls();if(!pending.beginPoll())throw new AssertionError("initial poll blocked");List<String> sent=new ArrayList<>();
  pending.mode("ratio",null);pending.ratio("2.5");
  if(pending.beginWrite()!=null||!pending.isBusy())throw new AssertionError("write admitted during busy poll");
  pending.complete(null,true);while(pending.hasPending()){PendingControls.Action action=pending.beginWrite();if(action==null)throw new AssertionError("pending field did not resume after poll");sent.add(action.command);pending.complete(action,true);}
  if(!sent.equals(Arrays.asList("ratio 2.5","mode ratio")))throw new AssertionError("busy poll lost a field: "+sent);
  pending.ratio("3");PendingControls.Action first=pending.beginWrite();pending.ratio("4");pending.complete(first,true);
  if(!pending.hasPending()||!pending.next().command.equals("ratio 4"))throw new AssertionError("old reply cleared newer ratio");pending.acknowledge(pending.next());
  pending.mode("manual",8333333L);PendingControls.Action oldMode=pending.next();if(!oldMode.command.equals("mode manual 8333333"))throw new AssertionError("manual ns missing");pending.mode("max",null);pending.acknowledge(oldMode);
  if(!pending.next().command.equals("mode max"))throw new AssertionError("old reply cleared newer mode");
  pending.acknowledge(pending.next());if(pending.hasPending())throw new AssertionError("did not drain");
  pending.mode("manual",1234567L);pending.mode("max",null);sent.clear();while(pending.hasPending()){PendingControls.Action action=pending.next();sent.add(action.command);pending.acknowledge(action);}if(!sent.equals(Arrays.asList("mode manual 1234567","mode max")))throw new AssertionError("mode-only edit discarded pending manual value: "+sent);
  System.out.println("Pending control queue PASS: busy poll -> mode -> slider, independent fields, stale acknowledgements, manual ns");
 }
}
