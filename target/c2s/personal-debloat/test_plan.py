import importlib.util
import json
import pathlib
import tempfile
import unittest

spec=importlib.util.spec_from_file_location("plan",pathlib.Path(__file__).with_name("plan.py"))
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
POLICY=json.loads(pathlib.Path(__file__).with_name("packages.json").read_text())

class PlanTests(unittest.TestCase):
    def test_policy_guards(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)
            def apk(rel,pkg):
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(pkg)
            apk("system/system/app/Auto/base.apk","com.google.android.projection.gearhead")
            apk("system/system/app/Auto/split.apk","com.google.android.projection.gearhead")
            apk("system/system/app/Swift/base.apk","com.touchtype.swiftkey")
            apk("product/priv-app/Mixed/base.apk","com.google.android.cellbroadcastreceiver")
            apk("product/priv-app/Mixed/other.apk","com.google.android.cellbroadcastservice")
            apk("system/system/apex/embedded/base.apk","com.google.android.cellbroadcastreceiver")
            apk("system/system/app/GOS/base.apk","com.samsung.android.game.gos")
            apk("system/system/app/Emergency/base.apk","com.samsung.android.emergency")
            read=lambda p:p.read_text()
            result=mod.plan(root,POLICY,read)
            self.assertEqual({x["package"] for x in result["remove"]},{"com.google.android.projection.gearhead","com.samsung.android.emergency"})
            self.assertEqual(len(result["blocked"]),2)
            apk("system/system/app/Honeyboard/base.apk","com.samsung.android.honeyboard")
            result=mod.plan(root,POLICY,read)
            self.assertIn("com.touchtype.swiftkey",{x["package"] for x in result["remove"]})
    def test_protected_telephony(self):
        policy=dict(POLICY);policy["remove"]={"com.android.phone":"bad"}
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):mod.plan(pathlib.Path(d),policy)

if __name__=="__main__":unittest.main()
