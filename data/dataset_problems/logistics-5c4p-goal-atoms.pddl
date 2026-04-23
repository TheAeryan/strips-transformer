;;; Logistics problem (5 cities), small

(define (problem logistics-5c)
(:domain logistics)

(:objects c0 c1 c2 c3 c4 - city
          a0 a1 a2 a3 a4 - airport
          l00 l10 l20 l30 l40 - location
          t0 t1 t2 t3 t4 - truck
          ap0 - airplane
          p0 p1 p2 p3 - package)

(:init
    (at p0 a0)
    (at p0 a1)
    (at p0 a2)
    (at p0 a3)
    (at p0 a4)
    (at p0 l00)
    (at p0 l10)
    (at p0 l20)
    (at p0 l30)
    (at p0 l40)
    (at p1 a0)
    (at p1 a1)
    (at p1 a2)
    (at p1 a3)
    (at p1 a4)
    (at p1 l00)
    (at p1 l10)
    (at p1 l20)
    (at p1 l30)
    (at p1 l40)
    (at p2 a0)
    (at p2 a1)
    (at p2 a2)
    (at p2 a3)
    (at p2 a4)
    (at p2 l00)
    (at p2 l10)
    (at p2 l20)
    (at p2 l30)
    (at p2 l40)
    (at p3 a0)
    (at p3 a1)
    (at p3 a2)
    (at p3 a3)
    (at p3 a4)
    (at p3 l00)
    (at p3 l10)
    (at p3 l20)
    (at p3 l30)
    (at p3 l40)
)

(:goal
    (and)
)
)
