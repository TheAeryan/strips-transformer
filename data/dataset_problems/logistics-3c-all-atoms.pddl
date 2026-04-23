;;; Logistics problem (3 cities), small

(define (problem logistics-3c)
(:domain logistics)

(:objects c0 c1 c2 - city
          a0 a1 a2 - airport
          l00 l10 l20 - location
          t0 t1 t2 - truck
          ap0 - airplane
          p0 p1 - package)

(:init
    (at t0 a0)
    (at t0 l00)
    (at t1 a1)
    (at t1 l10)
    (at t2 a2)
    (at t2 l20)

    (at ap0 a0)
    (at ap0 a1)
    (at ap0 a2)

    (at p0 a0)
    (at p0 a1)
    (at p0 a2)
    (at p0 l00)
    (at p0 l10)
    (at p0 l20)
    (at p1 a0)
    (at p1 a1)
    (at p1 a2)
    (at p1 l00)
    (at p1 l10)
    (at p1 l20)

    (in p0 t0)
    (in p0 t1)
    (in p0 t2)
    (in p0 ap0)
    (in p1 t0)
    (in p1 t1)
    (in p1 t2)
    (in p1 ap0)
)

(:goal
    (and)
)
)
