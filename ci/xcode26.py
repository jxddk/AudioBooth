import pathlib, re

project = pathlib.Path("AudioBooth/AudioBooth.xcodeproj")
text = pathlib.Path("ci/project.pbxproj").read_text()


def swap(old, new, count=1):
    global text
    assert text.count(old) >= 1, old
    text = text.replace(old, new, count)


for name, old, new in [("purchases-ios-spm", "5.89.0", "5.102.3"), ("swift-log", "1.15.1", "1.17.0"), ("KSCrash", "2.6.0", "2.6.1")]:
    swap(f"version = {old};", f"version = {new};")
swap("\t\t\t\t3FBEA0702E8CD49400976BA0 /* Embed Watch Content */,\n", "")
swap("\t\t\t\t3FBEA06E2E8CD49400976BA0 /* PBXTargetDependency */,\n", "")
cast = {"ref": "C0A5700000000000000000A1", "product": "C0A5700000000000000000A2", "file": "C0A5700000000000000000A3"}
swap("/* End XCRemoteSwiftPackageReference section */", f"""\t\t{cast['ref']} = {{
			isa = XCRemoteSwiftPackageReference;
			repositoryURL = "https://github.com/googlecast/google-cast-ios-sdk.git";
			requirement = {{
				kind = exactVersion;
				version = 4.8.4;
			}};
		}};
/* End XCRemoteSwiftPackageReference section */""")
swap("/* End XCSwiftPackageProductDependency section */", f"""\t\t{cast['product']} = {{
			isa = XCSwiftPackageProductDependency;
			package = {cast['ref']};
			productName = GoogleCastDynamic;
		}};
/* End XCSwiftPackageProductDependency section */""")
swap("/* End PBXBuildFile section */", f"\t\t{cast['file']} = {{isa = PBXBuildFile; productRef = {cast['product']}; }};\n/* End PBXBuildFile section */")
swap("\t\t\t\t3FEB781E2F059A3B00618BF9 /* Reporting in Frameworks */,\n", f"\t\t\t\t3FEB781E2F059A3B00618BF9 /* Reporting in Frameworks */,\n\t\t\t\t{cast['file']},\n")
swap("\t\t\t\t3FEB781D2F059A3B00618BF9 /* Reporting */,\n", f"\t\t\t\t3FEB781D2F059A3B00618BF9 /* Reporting */,\n\t\t\t\t{cast['product']},\n")
swap("packageReferences = (\n", f"packageReferences = (\n\t\t\t\t{cast['ref']},\n")
(project / "project.xcproj").unlink()
(project / "project.pbxproj").write_text(text)

app = pathlib.Path("AudioBooth/AudioBooth")
(app / "Extensions/GeometryProxy+Division.swift").write_text("""import SwiftUI

extension GeometryProxy {
  var leadingPanelWidth: CGFloat? { nil }
  var topPanelHeight: CGFloat? { nil }
}
""")
(app / "Extensions/View+HingeStatus.swift").write_text("""import SwiftUI

extension EnvironmentValues {
  @Entry var isPartiallyFolded: Bool = false
}

extension View {
  func observesHinge() -> some View { self }
  func onHingeStateChange(_ action: @escaping (_ hasHinge: Bool, _ isClosed: Bool) -> Void) -> some View { self }
}
""")
(app / "Screens/EbookReader/GeometryProxy+ReaderInsets.swift").write_text("""import SwiftUI

extension GeometryProxy {
  func topCornerInsets(at y: CGFloat) -> EdgeInsets { EdgeInsets() }
}
""")
player = app / "Screens/BookPlayer/BookPlayer.swift"
source, n = re.subn(r"if #available\(iOS 27\.1, \*\) \{\n\s+airPlayToolbarItem\n\s+\.axisBehavior\(\.verticalPreferred\)\n\s+\} else \{\n\s+airPlayToolbarItem\n\s+\}", "airPlayToolbarItem", player.read_text())
assert n == 1
player.write_text(source)

chapters = app / "Screens/EbookReader/ChapterProgress/ChapterProgressViewModel.swift"
source, n = re.subn(r"(screens \* columns, )fraction\)", r"\1Double(fraction))", chapters.read_text())
assert n == 1
chapters.write_text(source)
