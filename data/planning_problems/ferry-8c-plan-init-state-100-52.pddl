;;; Ferry problem

(define (problem ferry-8c-plan-init-state-100-52)
(:domain ferry)

(:objects 
c0 c1 c2 c3 c4 c5 c6 c7 - car
          p0 p1 p2 p3 p4 p5 p6 - port)

(:init
    (empty)
    (at c0 p5)
    (at c1 p3)
    (at c2 p1)
    (at c3 p5)
    (at c4 p6)
    (at c5 p5)
    (at c6 p3)
    (at c7 p1)
    (at-ferry p5)
)

(:goal
    (and
        (at c0 p2)
        (at c1 p4)
        (at c2 p4)
        (at c3 p5)
        (at c4 p2)
        (at c5 p5)
        (at c6 p1)
        (at c7 p1)
    )
)
)
