import re
import shutil
import subprocess

import pytest

from conftest import BENCH

SPRING = BENCH / "spring-loom"
STUBS = {
    "org/springframework/boot/SpringApplication.java":
        "package org.springframework.boot; public class SpringApplication { "
        "public static Object run(Class<?> c, String... a) { return null; } }",
    "org/springframework/boot/autoconfigure/SpringBootApplication.java":
        "package org.springframework.boot.autoconfigure; public @interface SpringBootApplication {}",
    "org/springframework/beans/factory/annotation/Value.java":
        "package org.springframework.beans.factory.annotation; public @interface Value { String value(); }",
    "org/springframework/web/bind/annotation/GetMapping.java":
        "package org.springframework.web.bind.annotation; public @interface GetMapping { String[] value() default {}; }",
    "org/springframework/web/bind/annotation/RestController.java":
        "package org.springframework.web.bind.annotation; public @interface RestController {}",
}


def test_spring_boot_supports_virtual_threads():
    v = re.search(r"spring-boot-starter-parent</artifactId>\s*<version>(\d+)\.(\d+)", (SPRING / "pom.xml").read_text())
    pom = (SPRING / "pom.xml").read_text()
    assert (int(v.group(1)), int(v.group(2))) >= (3, 2) and "<java.version>21</java.version>" in pom


def test_connections_capped_10000():
    props = (SPRING / "src/main/resources/application.properties").read_text()
    assert "server.tomcat.max-connections=10000" in props


def test_virtual_threads_enabled():
    props = (SPRING / "src/main/resources/application.properties").read_text()
    assert "spring.threads.virtual.enabled=true" in props and "server.port=${PORT:8004}" in props


def test_endpoints_present():
    src = (SPRING / "src/main/java/vn/hcmut/spe/loom/WorkController.java").read_text()
    assert '@GetMapping("/work")' in src and '@GetMapping("/thread")' in src


def test_controller_compiles(tmp_path):
    javac = shutil.which("javac")
    if javac is None:
        pytest.skip("chưa cài JDK")
    for rel, code in STUBS.items():
        f = tmp_path / "stubs" / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(code)
    sources = [str(p) for p in (tmp_path / "stubs").rglob("*.java")]
    sources += [str(p) for p in (SPRING / "src/main/java").rglob("*.java")]
    r = subprocess.run([javac, "--release", "21", "-d", str(tmp_path / "out"), *sources], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
