# Third-Party Notices / 第三方声明

## License selection / 协议选择

本项目自有代码采用 **Apache-2.0 License**。项目直接依赖均为宽松型许可证（BSD、Apache-2.0、MIT/MIT-0），未发现 GPL、AGPL、LGPL 等 copyleft 约束；Apache-2.0 与这些许可证兼容，并提供更明确的专利授权条款。

This project's original code is licensed under **Apache-2.0 License**. Its direct dependencies use permissive licenses (BSD, Apache-2.0, MIT/MIT-0). No GPL, AGPL, LGPL, or other copyleft restriction was identified. Apache-2.0 is compatible with those licenses and provides an explicit patent grant.

## Direct runtime and development dependencies / 直接运行与开发依赖

| Package / 包 | Version / 版本 | License / 许可证 |
| --- | --- | --- |
| httpx | 0.29.0 | BSD-3-Clause |
| segno | 1.6.6 | BSD-3-Clause |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause |
| cffi | 2.1.1 | MIT-0 |
| pycparser | 3.12 | BSD-3-Clause |
| pytest | 9.2.0 | MIT |

## Notes / 说明

- 本仓库的 Apache-2.0 许可证只覆盖本项目自有代码，不重新授权第三方依赖包。
- 第三方依赖保留各自版权声明、许可证文本和免责声明；安装后可在对应 Python 包目录的 `LICENSE`、`LICENSES` 或元数据中查看完整文本。
- 传递依赖（如 anyio、certifi、httpcore、idna、iniconfig、packaging、pluggy、pygments 等）同样随各自包声明许可证；部署前可按 `pip show <package>` 再次核对。
- 分发包含本项目代码的衍生作品时，请同时保留 `NOTICE` 文件中的归属信息。

The Apache-2.0 license in this repository applies only to this project's original code and does not relicense third-party packages. Third-party packages retain their own copyright notices, license texts, and disclaimers; after installation, check the `LICENSE`, `LICENSES`, or metadata files in the corresponding Python package directory. Transitive dependencies retain their own licenses as well; verify them with `pip show <package>` before deployment. If you distribute derivatives that include this project, retain the attribution notices in `NOTICE`.
