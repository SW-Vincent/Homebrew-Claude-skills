// Copyright 2012 Google Inc. All rights reserved.
 
 (function(w,g){w[g]=w[g]||{};
 w[g].e=function(s){return eval(s);};})(window,'google_tag_manager');
 
(function(){

var data = {"resource": {"version": "5", "macros": [{"function": "__e"}, {"function": "__v", "vtp_dataLayerVersion": 2, "vtp_setDefaultValue": false, "vtp_name": "marketingAllowed"}, {"function": "__v", "vtp_dataLayerVersion": 2, "vtp_setDefaultValue": false, "vtp_name": "ecommerce.value"}], "tags": [{"function": "__googtag", "metadata": ["map"], "once_per_load": true, "vtp_tagId": "G-XXXXXXXXXX", "tag_id": 10}, {"function": "__gaawe", "metadata": ["map"], "once_per_event": true, "vtp_sendEcommerceData": true, "vtp_getEcommerceDataFrom": "dataLayer", "vtp_eventName": "purchase", "vtp_measurementIdOverride": "G-XXXXXXXXXX", "tag_id": 11}, {"function": "__awct", "metadata": ["map"], "once_per_event": true, "vtp_conversionValue": ["macro", 2], "vtp_conversionId": "000000000", "vtp_conversionLabel": "XXXXXXXXXXXX", "vtp_enableConversionLinker": true, "tag_id": 20}, {"function": "__cvt_ABC12", "metadata": ["map"], "once_per_event": true, "vtp_pixelId": "000000000000000", "vtp_standardEventName": "PageView", "vtp_eventName": "standard", "tag_id": 30}, {"function": "__cvt_ABC12", "metadata": ["map"], "once_per_event": true, "vtp_pixelId": "000000000000000", "vtp_standardEventName": "Purchase", "vtp_eventName": "standard", "vtp_value": ["macro", 2], "tag_id": 31}], "predicates": [{"function": "_eq", "arg0": ["macro", 0], "arg1": "page_view"}, {"function": "_eq", "arg0": ["macro", 1], "arg1": "granted"}, {"function": "_eq", "arg0": ["macro", 0], "arg1": "checkout_completed"}], "rules": [[["if", 0], ["add", 0]], [["if", 2], ["add", 1, 2]], [["if", 0, 1], ["add", 3]], [["if", 2, 1], ["add", 4]]]}, "runtime": [], "entities": {}, "blob": {"1": "5"}, "permissions": {"__cvt_ABC12": {"inject_script": {"urls": ["https://connect.vendor-example.com/*"]}, "access_globals": {"keys": [{"key": "fbq", "read": true, "write": true, "execute": true}]}}}, "sandboxed_scripts": [], "security_groups": {"google": ["__e", "__v", "__googtag", "__gaawe", "__awct"]}};

/* ... GTM runtime code omitted ... */
})();
