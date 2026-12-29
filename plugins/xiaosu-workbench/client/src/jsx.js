// 经典 JSX 转换（jsxFactory: h, jsxFragment: Fragment）所需的工厂导出。
// 每个 JSX 文件都必须显式 `import { h, Fragment } from './jsx.js'`。
import React from 'react'

export const h = React.createElement
export const Fragment = React.Fragment
