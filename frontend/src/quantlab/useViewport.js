import { useEffect, useState } from 'react'

/* 视口宽度监听：用于手机 / 平板 / 桌面自适应（折叠屏展开、横竖屏切换都会触发）。 */
export function useViewport() {
  const [width, setWidth] = useState(() => (typeof window !== 'undefined' ? window.innerWidth : 1280))

  useEffect(() => {
    let timer = null
    const onChange = () => {
      clearTimeout(timer)
      timer = setTimeout(() => setWidth(window.innerWidth), 100)
    }
    window.addEventListener('resize', onChange)
    window.addEventListener('orientationchange', onChange)
    return () => {
      clearTimeout(timer)
      window.removeEventListener('resize', onChange)
      window.removeEventListener('orientationchange', onChange)
    }
  }, [])

  return { width, mobile: width <= 760, tablet: width <= 1024 }
}
