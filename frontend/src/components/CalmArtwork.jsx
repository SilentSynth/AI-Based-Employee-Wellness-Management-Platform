import { useId } from "react";

export default function CalmArtwork({ className = "" }) {
  const id = useId().replaceAll(":", "");
  return <svg className={`calm-artwork ${className}`} viewBox="0 0 260 200" fill="none" aria-hidden="true">
    <defs><linearGradient id={`${id}-arch`} x1="55" y1="35" x2="195" y2="180" gradientUnits="userSpaceOnUse"><stop stopColor="#a698df"/><stop offset="1" stopColor="#d4c7fa"/></linearGradient><linearGradient id={`${id}-leaf`} x1="170" y1="115" x2="226" y2="180" gradientUnits="userSpaceOnUse"><stop stopColor="#83b6a2"/><stop offset="1" stopColor="#c1dece"/></linearGradient></defs>
    <circle cx="130" cy="100" r="87" stroke="currentColor" strokeOpacity=".15" strokeDasharray="3 7"/>
    <circle cx="194" cy="45" r="24" fill="#efc98b"/>
    <path d="M58 177V99a70 70 0 0 1 140 0v78H58Z" fill={`url(#${id}-arch)`}/>
    <path d="M80 177v-77a48 48 0 0 1 96 0v77" stroke="white" strokeOpacity=".4"/>
    <path d="M102 177v-76a26 26 0 0 1 52 0v76" stroke="white" strokeOpacity=".5"/>
    <path d="M171 177c-1-34 12-57 52-64 2 36-14 58-52 64Z" fill={`url(#${id}-leaf)`}/>
    <path d="m172 176 33-43" stroke="#507e6e" strokeOpacity=".6" strokeLinecap="round"/>
    <path d="M57 158c-24-1-34-13-36-35 24-1 36 10 36 35Z" fill="#a8c7bd"/>
    <path d="m38 140 21 29" stroke="#507e6e" strokeOpacity=".6" strokeLinecap="round"/>
    <path d="M30 177h202" stroke="currentColor" strokeOpacity=".25" strokeLinecap="round"/>
    <path d="m41 54 3-9 3 9 9 3-9 3-3 9-3-9-9-3 9-3Z" fill="currentColor" opacity=".6"/>
    <circle cx="228" cy="87" r="4" fill="currentColor" opacity=".3"/>
  </svg>;
}
